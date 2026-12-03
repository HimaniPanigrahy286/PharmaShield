from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db, require_roles
from app.core.rate_limit import rate_limit_verify
from app.db.enums import UserRole
from app.modules.traceability import service
from app.modules.traceability.schemas import QRStatusOut, VerifyResponse
from app.modules.users.models import User

batches_qr_router = APIRouter(tags=["traceability"])
verify_router = APIRouter(tags=["traceability"])
router = APIRouter()


@batches_qr_router.get("/{batch_id}/qr")
def get_batch_qr_png(
    batch_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> Response:
    png_bytes = service.get_qr_image(db, batch_id)
    return Response(content=png_bytes, media_type="image/png")


@batches_qr_router.post("/{batch_id}/qr/revoke", response_model=QRStatusOut)
def revoke_batch_qr(
    batch_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.admin)),
) -> QRStatusOut:
    qr = service.revoke_qr(db, batch_id, actor_id=admin.id)
    return QRStatusOut(batch_id=qr.batch_id, token=qr.token, is_revoked=qr.is_revoked)


@batches_qr_router.post("/{batch_id}/qr/regenerate", response_model=QRStatusOut)
def regenerate_batch_qr(
    batch_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles(UserRole.admin)),
) -> QRStatusOut:
    qr = service.regenerate_qr(db, batch_id, actor_id=admin.id)
    return QRStatusOut(batch_id=qr.batch_id, token=qr.token, is_revoked=qr.is_revoked)


@verify_router.get("/{token}", response_model=VerifyResponse, dependencies=[Depends(rate_limit_verify)])
def verify_batch_token(token: str, db: Session = Depends(get_db)) -> VerifyResponse:
    return service.build_public_view(db, token)
