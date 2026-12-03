from app.db.enums import UserRole

ALL_ROLES = tuple(role.value for role in UserRole)

DEFAULT_GAP_FACTOR = 3
MAX_PLAUSIBLE_TEMP_C = 60.0
MIN_PLAUSIBLE_TEMP_C = -90.0

QUALITY_DISCLAIMER = (
    "A temperature excursion does not automatically mean that medicine is damaged. "
    "Actual quality decisions must be based on validated, product-specific stability information "
    "and reviewed by an authorised quality officer."
)

RISK_DEMO_DISCLAIMER = (
    "Risk predictions are generated using simulated/demonstration cold-chain data and should be "
    "used as decision-support alongside operational and quality checks."
)

TRACEABILITY_DISCLAIMER = (
    "Batch verification displays recorded shipment, temperature, and review information. "
    + QUALITY_DISCLAIMER
)
