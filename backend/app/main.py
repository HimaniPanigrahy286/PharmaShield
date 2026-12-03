import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.logging import setup_logging
from app.core.security import hash_password
from app.db.enums import UserRole
import app.db.session as db_session
from app.modules.alerts.subscribers import register as register_alert_subscribers
from app.modules.alerts.websocket import manager as ws_manager
from app.modules.alerts.websocket import ws_router
from app.modules.users.models import User
from app.modules.weather.service import register_subscribers as register_weather_subscribers

setup_logging()


def _bootstrap_initial_admin() -> None:
    if not settings.INITIAL_ADMIN_EMAIL or not settings.INITIAL_ADMIN_PASSWORD:
        return
    db = db_session.SessionLocal()
    try:
        has_admin = db.query(User.id).filter(User.role == UserRole.admin).first() is not None
        if not has_admin:
            admin = User(
                full_name="Initial Admin",
                email=settings.INITIAL_ADMIN_EMAIL.strip().lower(),
                password_hash=hash_password(settings.INITIAL_ADMIN_PASSWORD),
                role=UserRole.admin,
                organisation="PharmaShield",
                is_active=True,
            )
            db.add(admin)
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.ENVIRONMENT.lower() == "production":
        if settings.JWT_SECRET.startswith("change-me") or len(settings.JWT_SECRET) < 32:
            raise RuntimeError("Unsafe JWT_SECRET in production environment")

    ws_manager.loop = asyncio.get_running_loop()
    _bootstrap_initial_admin()

    # Himani's event subscribers
    register_weather_subscribers()
    register_alert_subscribers()

    # Placeholder for Trishala's startup hooks:
    # - Load ML model (risk/predictor.py)
    # - Register temperature, risk, and quality event subscribers
    # - Start APScheduler (app/jobs/scheduler.py)
    yield


_is_prod = settings.ENVIRONMENT.lower() == "production"

app = FastAPI(
    title="PharmaShield API",
    description="AI-Powered Cold Chain Failure Risk Prediction System",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

register_exception_handlers(app)
app.include_router(api_router, prefix="/api/v1")
app.include_router(ws_router)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
