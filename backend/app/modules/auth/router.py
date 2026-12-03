from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db
from app.core.rate_limit import extract_client_ip, rate_limit_login
from app.core.security import decode_token
from app.modules.auth import service
from app.modules.auth.schemas import CurrentUser, LoginRequest, RegisterRequest, TokenResponse
from app.modules.users.models import User

router = APIRouter(tags=["auth"])
_optional_bearer = HTTPBearer(auto_error=False)


def _get_optional_caller(
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None or not credentials.credentials:
        return None
    try:
        payload = decode_token(credentials.credentials)
        sub = payload.get("sub")
        if sub is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token claims",
            )
        user_id = int(sub)
    except (JWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    return user


@router.post("/register", response_model=CurrentUser, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    caller: User | None = Depends(_get_optional_caller),
) -> CurrentUser:
    return service.register_user(db, payload, caller=caller)


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    rate_limit_login(request, email=payload.email)
    return service.authenticate_user(db, payload, client_ip=extract_client_ip(request))


@router.get("/me", response_model=CurrentUser)
def get_me(current_user: User = Depends(get_current_user)) -> CurrentUser:
    return current_user
