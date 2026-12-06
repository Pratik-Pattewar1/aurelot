from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.api.deps import SessionDep, get_token_claims
from app.core.errors import AuthenticationError
from app.core.security import TokenClaims
from app.services import oauth

router = APIRouter(prefix="/auth/oauth", tags=["auth"])


class IntentRequest(BaseModel):
    account_type: Literal["user", "admin"]
    mode: Literal["signin", "register", "reauth"]


class IntentResponse(BaseModel):
    intent: str
    max_age: int


class CompleteRequest(BaseModel):
    intent: str = Field(min_length=10, max_length=512)


class CompleteResponse(BaseModel):
    role: Literal["bidder", "admin", "owner"]
    new_account: bool


@router.post("/intent", response_model=IntentResponse,
             summary="Signed, short-lived account-type intent for a Google sign-in (stored in an HttpOnly cookie)")
async def create_intent(
    body: IntentRequest, request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
) -> IntentResponse:
    # Stateless (HMAC-signed): nothing is stored until a signed-in user completes the flow.
    # A re-authentication intent is bound to the signed-in caller (bearer token required).
    user_id = None
    if body.mode == "reauth":
        claims = await run_in_threadpool(get_token_claims, request, credentials)  # JWKS fetch off the loop
        try:
            user_id = UUID(claims.user_id)
        except ValueError as exc:
            raise AuthenticationError("Invalid token subject") from exc
    token, ttl = oauth.issue_intent(request.app.state.settings, body.account_type, body.mode, user_id=user_id)
    return IntentResponse(intent=token, max_age=ttl)


@router.post("/complete", response_model=CompleteResponse,
             summary="After the Google code exchange: settle a new account's type or check an existing role")
async def complete(body: CompleteRequest, request: Request, session: SessionDep,
                   claims: Annotated[TokenClaims, Depends(get_token_claims)]) -> CompleteResponse:
    try:
        user_id = UUID(claims.user_id)
    except ValueError as exc:
        raise AuthenticationError("Invalid token subject") from exc
    result = await oauth.complete(session, request.app.state.settings, user_id, body.intent)
    return CompleteResponse(**result)
