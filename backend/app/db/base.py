from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Import all model modules so Alembic's target_metadata sees every table.
# Wrapped in try/except where Trishala's models may not exist yet.
import app.modules.users.models  # noqa: E402, F401
import app.modules.catalog.models  # noqa: E402, F401
import app.modules.shipments.models  # noqa: E402, F401
import app.modules.tracking.models  # noqa: E402, F401
import app.modules.weather.models  # noqa: E402, F401
import app.modules.alerts.models  # noqa: E402, F401
import app.modules.traceability.models  # noqa: E402, F401
import app.modules.risk.models  # noqa: E402, F401
import app.modules.quality.models  # noqa: E402, F401
import app.modules.audit.models  # noqa: E402, F401

# TODO: Replace try/except with a direct import once Trishala merges app/modules/temperature/models.py
try:
    import app.modules.temperature.models  # noqa: E402, F401
except ImportError:
    pass
