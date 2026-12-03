from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr

from app.db.enums import UserRole


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    role: UserRole
    organisation: str | None
    is_active: bool
    created_at: datetime


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = None
    organisation: str | None = None
    role: UserRole | None = None
    is_active: bool | None = None


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole
