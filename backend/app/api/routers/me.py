from fastapi import APIRouter, Request, Response, status

from app.api.deps import CurrentUserDep, SessionDep
from app.schemas.user import UserProfile
from app.services import accounts

router = APIRouter(tags=["account"])


@router.get("/me", response_model=UserProfile, summary="The signed-in user's profile and role")
async def read_me(user: CurrentUserDep, session: SessionDep, request: Request) -> UserProfile:
    # The first authenticated request after sign-up records the registration IP server-side, so the
    # capture never depends on a separate frontend call (idempotent; nothing for older accounts).
    await accounts.capture_registration(session, request.app.state.settings, request, user.id, user.created_at)
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        created_at=user.created_at,
    )


@router.post("/me/registration-context", summary="Record the IP observed at sign-up (once; Owner-only data)")
async def registration_context(user: CurrentUserDep, session: SessionDep, request: Request) -> dict:
    return await accounts.capture_registration(session, request.app.state.settings, request, user.id, user.created_at)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, summary="Delete my own account (when no auction record depends on it)")
async def delete_me(user: CurrentUserDep, session: SessionDep, request: Request) -> Response:
    await accounts.delete_self(session, request.app.state.auth_admin, user.id, user.role)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
