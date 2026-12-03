from fastapi import APIRouter

from app.modules.alerts.router import router as alerts_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.catalog.router import batches_router, medicines_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.reports.router import router as reports_router
from app.modules.shipments.router import router as shipments_router
from app.modules.traceability.router import batches_qr_router, verify_router
from app.modules.tracking.router import routes_router, shipments_tracking_router
from app.modules.users.router import router as users_router
from app.modules.weather.router import router as weather_router

api_router = APIRouter()

api_router.include_router(auth_router, prefix="/auth")
api_router.include_router(users_router, prefix="/users")
api_router.include_router(medicines_router, prefix="/medicines")
api_router.include_router(batches_router, prefix="/batches")
api_router.include_router(batches_qr_router, prefix="/batches")
api_router.include_router(shipments_router, prefix="/shipments")
api_router.include_router(shipments_tracking_router, prefix="/shipments")
api_router.include_router(routes_router, prefix="/routes")
api_router.include_router(weather_router, prefix="/weather")
api_router.include_router(alerts_router, prefix="/alerts")
api_router.include_router(verify_router, prefix="/verify")
api_router.include_router(reports_router, prefix="/reports")
api_router.include_router(dashboard_router, prefix="/dashboard")
api_router.include_router(audit_router, prefix="/audit")

# Trishala's routers (uncommented/mounted automatically when implemented):
for _module_path, _prefix in (
    ("app.modules.temperature.router", "/temperature"),
    ("app.modules.risk.router", "/risk"),
    ("app.modules.quality.router", "/quality"),
):
    try:
        _mod = __import__(_module_path, fromlist=["router"])
        if hasattr(_mod, "router"):
            api_router.include_router(_mod.router, prefix=_prefix)
    except ImportError:
        pass
