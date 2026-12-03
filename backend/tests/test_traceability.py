from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.constants import TRACEABILITY_DISCLAIMER
from app.db.enums import UserRole
from app.modules.traceability.models import BatchQR
from app.modules.users.models import User
from tests.conftest import auth_headers


def test_qr_generation_and_public_verify(
    client: TestClient, db_session: Session, users_by_role: dict[UserRole, User]
) -> None:
    admin = users_by_role[UserRole.admin]
    med = client.post(
        "/api/v1/medicines",
        json={"name": "Insulin Glargine", "min_temp_c": 2.0, "max_temp_c": 8.0},
        headers=auth_headers(admin),
    ).json()
    batch = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-QR-99",
            "medicine_id": med["id"],
            "quantity": 250,
            "manufactured_on": "2026-02-01",
            "expires_on": "2027-02-01",
        },
        headers=auth_headers(admin),
    ).json()

    qr_img_resp = client.get(f"/api/v1/batches/{batch['id']}/qr", headers=auth_headers(admin))
    assert qr_img_resp.status_code == 200
    assert qr_img_resp.headers["content-type"] == "image/png"
    assert qr_img_resp.content.startswith(b"\x89PNG")

    qr_row = db_session.query(BatchQR).filter(BatchQR.batch_id == batch["id"]).first()
    assert qr_row is not None
    old_token = qr_row.token

    # Public verify without login
    verify_resp = client.get(f"/api/v1/verify/{old_token}")
    assert verify_resp.status_code == 200
    data = verify_resp.json()
    expected_keys = {
        "batch_code",
        "medicine_name",
        "manufacturer",
        "required_min_temp_c",
        "required_max_temp_c",
        "manufactured_on",
        "expires_on",
        "shipment_code",
        "source_name",
        "dest_name",
        "delivery_status",
        "temperature_summary",
        "excursions",
        "latest_risk_category",
        "review_status",
        "disclaimer",
    }
    assert set(data.keys()) == expected_keys

    def _collect_keys(obj) -> set[str]:
        keys: set[str] = set()
        if isinstance(obj, dict):
            for k, v in obj.items():
                keys.add(k)
                keys |= _collect_keys(v)
        elif isinstance(obj, list):
            for item in obj:
                keys |= _collect_keys(item)
        return keys

    forbidden = {"created_by", "email", "user_id", "password_hash", "audit", "id"}
    assert forbidden.isdisjoint(_collect_keys(data))
    assert data["batch_code"] == "BATCH-QR-99"
    assert data["medicine_name"] == "Insulin Glargine"
    assert data["disclaimer"] == TRACEABILITY_DISCLAIMER

    missing_404 = client.get("/api/v1/verify/nonexistent-token-xyz")
    assert missing_404.status_code == 404

    # Revoke QR -> verify returns identical 404
    revoke_resp = client.post(f"/api/v1/batches/{batch['id']}/qr/revoke", headers=auth_headers(admin))
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["is_revoked"] is True
    revoked_404 = client.get(f"/api/v1/verify/{old_token}")
    assert revoked_404.status_code == 404
    assert revoked_404.json() == missing_404.json()

    # Regenerate QR -> new token works
    regen_resp = client.post(f"/api/v1/batches/{batch['id']}/qr/regenerate", headers=auth_headers(admin))
    assert regen_resp.status_code == 200
    new_token = regen_resp.json()["token"]
    assert new_token != old_token
    assert client.get(f"/api/v1/verify/{new_token}").status_code == 200
