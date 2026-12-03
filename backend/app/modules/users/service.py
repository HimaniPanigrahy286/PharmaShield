from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.db.enums import UserRole
from app.modules.audit.service import log_action
from app.modules.users.models import User
from app.modules.users.schemas import UserUpdate


def list_users(db: Session) -> list[User]:
    return db.query(User).order_by(User.id.asc()).all()


def get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError(f"User {user_id} not found")
    return user


def update_user(db: Session, user_id: int, data: UserUpdate, actor_id: int | None = None) -> User:
    user = get_user(db, user_id)

    demoting_admin = user.role == UserRole.admin and data.role is not None and data.role != UserRole.admin
    deactivating_admin = user.role == UserRole.admin and data.is_active is False
    if actor_id is not None and actor_id == user.id and (demoting_admin or deactivating_admin):
        raise ConflictError("Admins cannot demote or deactivate themselves")

    if demoting_admin or deactivating_admin:
        active_admins = (
            db.query(User)
            .filter(User.role == UserRole.admin, User.is_active.is_(True))
            .count()
        )
        if active_admins <= 1:
            raise ConflictError("Cannot demote or deactivate the last active admin")

    changes: dict = {}

    if data.full_name is not None and data.full_name != user.full_name:
        user.full_name = data.full_name
        changes["full_name"] = data.full_name
    if data.organisation is not None and data.organisation != user.organisation:
        user.organisation = data.organisation
        changes["organisation"] = data.organisation
    if data.role is not None and data.role != user.role:
        changes["old_role"] = user.role.value
        changes["new_role"] = data.role.value
        user.role = data.role
    if data.is_active is not None and data.is_active != user.is_active:
        user.is_active = data.is_active
        changes["is_active"] = data.is_active

    db.commit()
    db.refresh(user)

    if changes:
        log_action(
            db,
            user_id=actor_id,
            action="user_updated",
            entity_type="user",
            entity_id=user.id,
            detail=changes,
        )
    return user


def change_role(db: Session, user_id: int, role: UserRole, actor_id: int | None = None) -> User:
    return update_user(db, user_id, UserUpdate(role=role), actor_id=actor_id)


def set_active(db: Session, user_id: int, is_active: bool, actor_id: int | None = None) -> User:
    return update_user(db, user_id, UserUpdate(is_active=is_active), actor_id=actor_id)
