import logging
import secrets
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import TRACEABILITY_DISCLAIMER
from app.core.errors import NotFoundError
from app.db.enums import ReviewStatus
from app.modules.audit.service import log_action
from app.modules.catalog.models import Batch, Medicine
from app.modules.shipments.models import Shipment
from app.modules.traceability.models import BatchQR
from app.modules.traceability.qr_generator import make_qr_png
from app.modules.traceability.schemas import VerifyResponse

logger = logging.getLogger(__name__)


def create_qr(db: Session, batch_id: int, commit: bool = True) -> BatchQR:
    """Create or return an existing non-revoked QR record for a batch."""
    existing = db.query(BatchQR).filter(BatchQR.batch_id == batch_id).first()
    if existing is not None:
        return existing

    batch = db.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError(f"Batch {batch_id} not found")

    qr = BatchQR(
        batch_id=batch_id,
        token=secrets.token_urlsafe(16),
        is_revoked=False,
    )
    db.add(qr)
    if commit:
        db.commit()
        db.refresh(qr)
    else:
        db.flush()
    return qr


def get_qr_image(db: Session, batch_id: int) -> bytes:
    qr = db.query(BatchQR).filter(BatchQR.batch_id == batch_id).first()
    if qr is None:
        qr = create_qr(db, batch_id)
    if qr.is_revoked:
        raise NotFoundError("QR code for this batch has been revoked")

    verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify/{qr.token}"
    return make_qr_png(verify_url)


def revoke_qr(db: Session, batch_id: int, actor_id: int | None = None) -> BatchQR:
    qr = db.query(BatchQR).filter(BatchQR.batch_id == batch_id).first()
    if qr is None:
        raise NotFoundError(f"QR record for batch {batch_id} not found")
    qr.is_revoked = True
    log_action(db, actor_id, "qr.revoke", "batch_qr", qr.id, {"batch_id": batch_id}, commit=False)
    db.commit()
    db.refresh(qr)
    return qr


def regenerate_qr(db: Session, batch_id: int, actor_id: int | None = None) -> BatchQR:
    batch = db.get(Batch, batch_id)
    if batch is None:
        raise NotFoundError(f"Batch {batch_id} not found")
    qr = db.query(BatchQR).filter(BatchQR.batch_id == batch_id).first()
    if qr is None:
        qr = BatchQR(batch_id=batch_id, token=secrets.token_urlsafe(16), is_revoked=False)
        db.add(qr)
        db.flush()
    else:
        qr.token = secrets.token_urlsafe(16)
        qr.is_revoked = False
    log_action(db, actor_id, "qr.regenerate", "batch_qr", qr.id, {"batch_id": batch_id}, commit=False)
    db.commit()
    db.refresh(qr)
    return qr


def build_public_view(db: Session, token: str) -> VerifyResponse:
    qr = db.query(BatchQR).filter(BatchQR.token == token, BatchQR.is_revoked.is_(False)).first()
    if qr is None:
        raise NotFoundError("Verification token not found or revoked")

    batch = db.get(Batch, qr.batch_id)
    if batch is None:
        raise NotFoundError("Batch not found")

    medicine = db.get(Medicine, batch.medicine_id)
    if medicine is None:
        raise NotFoundError("Medicine not found")

    shipment = (
        db.query(Shipment)
        .filter(Shipment.batch_id == batch.id)
        .order_by(Shipment.created_at.desc(), Shipment.id.desc())
        .first()
    )

    temp_summary: dict[str, Any] | None = None
    excursions_list: list[dict[str, Any]] = []
    latest_risk_category: str | None = None
    review_status = ReviewStatus.not_required.value

    if shipment is not None:
        latest_risk_category = shipment.latest_risk_category.value if shipment.latest_risk_category else None

        try:
            from app.modules.temperature.service import get_analysis_summary, get_excursions

            res = get_analysis_summary(db, shipment.id)
            temp_summary = res.model_dump() if hasattr(res, "model_dump") else dict(res)
            excs = get_excursions(db, shipment.id)
            excursions_list = [e.model_dump() if hasattr(e, "model_dump") else dict(e) for e in excs]
        except ImportError:
            pass
        except Exception:
            logger.exception("Failed to load temperature data for shipment %s", shipment.id)

        try:
            from app.modules.risk.service import get_latest_risk

            risk = get_latest_risk(db, shipment.id)
            if risk is not None and getattr(risk, "category", None) is not None:
                cat = risk.category
                latest_risk_category = cat.value if hasattr(cat, "value") else str(cat)
        except ImportError:
            pass
        except Exception:
            logger.exception("Failed to load risk data for shipment %s", shipment.id)

        try:
            from app.modules.quality.service import get_review_status

            review_status = get_review_status(db, shipment.id)
        except ImportError:
            pass
        except Exception:
            logger.exception("Failed to load quality review status for shipment %s", shipment.id)

    return VerifyResponse(
        batch_code=batch.batch_code,
        medicine_name=medicine.name,
        manufacturer=medicine.manufacturer,
        required_min_temp_c=medicine.min_temp_c,
        required_max_temp_c=medicine.max_temp_c,
        manufactured_on=batch.manufactured_on,
        expires_on=batch.expires_on,
        shipment_code=shipment.shipment_code if shipment else None,
        source_name=shipment.source_name if shipment else None,
        dest_name=shipment.dest_name if shipment else None,
        delivery_status=shipment.status.value if shipment else None,
        temperature_summary=temp_summary,
        excursions=excursions_list,
        latest_risk_category=latest_risk_category,
        review_status=review_status,
        disclaimer=TRACEABILITY_DISCLAIMER,
    )
