from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

Role = Literal["bidder", "admin", "owner"]


class UserProfile(BaseModel):
    id: UUID
    email: str | None
    full_name: str
    role: Role
    created_at: datetime
