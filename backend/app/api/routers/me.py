from fastapi import APIRouter

from app.api.deps import CurrentUserDep
from app.schemas.user import UserProfile

router = APIRouter(tags=["account"])


@router.get("/me", response_model=UserProfile, summary="The signed-in user's profile and role")
async def read_me(user: CurrentUserDep) -> UserProfile:
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,  # type: ignore[arg-type]
        created_at=user.created_at,
    )
