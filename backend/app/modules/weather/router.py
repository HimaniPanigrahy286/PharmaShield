from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.deps import get_db, require_roles
from app.db.enums import UserRole
from app.modules.users.models import User
from app.modules.weather import service
from app.modules.weather.schemas import WeatherOut

router = APIRouter(tags=["weather"])


@router.get("/{shipment_id}", response_model=list[WeatherOut])
def get_shipment_weather(
    shipment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics, UserRole.quality)),
) -> list[WeatherOut]:
    return service.list_weather(db, shipment_id, user=user)


@router.post("/{shipment_id}/refresh", response_model=list[WeatherOut], status_code=status.HTTP_201_CREATED)
def refresh_shipment_weather(
    shipment_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(UserRole.admin, UserRole.logistics)),
) -> list[WeatherOut]:
    return service.refresh_weather(db, shipment_id, user=user)
