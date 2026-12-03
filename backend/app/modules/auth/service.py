from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.core.security import create_access_token, hash_password, verify_password
from app.db.enums import UserRole
from app.modules.audit.service import log_action
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse
from app.modules.users.models import User

# Precomputed Argon2 hash used to keep login response timing uniform when email is unknown.
_DUMMY_HASH = hash_password("pharmashield-timing-guard")


def register_user(db: Session, data: RegisterRequest, caller: User | None = None) -> User:
    """Register a user. Public sign-up is forced to role hospital; admin may specify any role."""
    email = data.email.strip().lower()
    existing = db.query(User).filter(User.email == email).first()
    if existing is not None:
        raise ValidationFailed("An account with this email already exists")

    assigned_role = UserRole.hospital
    if caller is not None and caller.role == UserRole.admin and data.role is not None:
        assigned_role = data.role

    user = User(
        full_name=data.full_name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        role=assigned_role,
        organisation=data.organisation,
        is_active=True,
    )
    try:
        with db.begin_nested():
            db.add(user)
            db.flush()
    except IntegrityError:
        raise ValidationFailed("An account with this email already exists")

    log_action(
        db,
        user_id=caller.id if caller is not None else user.id,
        action="auth.register",
        entity_type="user",
        entity_id=user.id,
        detail={"email": user.email, "role": user.role.value},
        commit=False,
    )
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, data: LoginRequest, client_ip: str = "unknown") -> TokenResponse:
    """Verify credentials with uniform error and timing behaviour."""
    email = data.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()

    if user is None:
        verify_password(data.password, _DUMMY_HASH)
        log_action(
            db,
            user_id=None,
            action="auth.login_failed",
            entity_type="user",
            entity_id=None,
            detail={"email": email, "ip": client_ip},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    password_ok = verify_password(data.password, user.password_hash)
    if not password_ok or not user.is_active:
        log_action(
            db,
            user_id=user.id,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id,
            detail={"email": email, "ip": client_ip},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    log_action(
        db,
        user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        detail={"email": email, "ip": client_ip},
    )
    token = create_access_token(sub=user.id, role=user.role.value)
    return TokenResponse(access_token=token, token_type="bearer", role=user.role)
