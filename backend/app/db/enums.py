import enum


class UserRole(str, enum.Enum):
    admin = "admin"
    logistics = "logistics"
    quality = "quality"
    hospital = "hospital"


class ShipmentStatus(str, enum.Enum):
    created = "created"
    in_transit = "in_transit"
    delayed = "delayed"
    delivered = "delivered"
    cancelled = "cancelled"


class RiskCategory(str, enum.Enum):
    low = "low"
    moderate = "moderate"
    high = "high"


class ExcursionType(str, enum.Enum):
    high = "high"
    low = "low"


class ReadingFlag(str, enum.Enum):
    ok = "ok"
    invalid = "invalid"
    duplicate = "duplicate"
    suspect = "suspect"


class ReviewStatus(str, enum.Enum):
    not_required = "not_required"
    pending = "pending"
    approved_for_use = "approved_for_use"
    rejected = "rejected"
    needs_manufacturer_input = "needs_manufacturer_input"


class AlertType(str, enum.Enum):
    high_temp = "high_temp"
    low_temp = "low_temp"
    high_risk = "high_risk"
    delay = "delay"
    missing_data = "missing_data"
    quality_review = "quality_review"
