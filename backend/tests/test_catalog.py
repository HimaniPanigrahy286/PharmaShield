from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.db.enums import UserRole
from app.modules.catalog.models import Batch
from app.modules.users.models import User
from tests.conftest import auth_headers


def test_medicine_temp_validation(client: TestClient, users_by_role: dict[UserRole, User]) -> None:
    resp = client.post(
        "/api/v1/medicines",
        json={
            "name": "Invalid Vaccine",
            "min_temp_c": 10.0,
            "max_temp_c": 5.0,
        },
        headers=auth_headers(users_by_role[UserRole.admin]),
    )
    assert resp.status_code == 422


def test_medicine_and_batch_crud_and_role_restrictions(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    med_payload = {
        "name": "Covishield Biologic",
        "manufacturer": "Serum Institute",
        "min_temp_c": 2.0,
        "max_temp_c": 8.0,
        "max_excursion_minutes": 45,
    }
    # Hospital cannot create medicine
    forbidden = client.post(
        "/api/v1/medicines",
        json=med_payload,
        headers=auth_headers(users_by_role[UserRole.hospital]),
    )
    assert forbidden.status_code == 403

    # Admin creates medicine
    med_resp = client.post(
        "/api/v1/medicines",
        json=med_payload,
        headers=auth_headers(users_by_role[UserRole.admin]),
    )
    assert med_resp.status_code == 201
    med_id = med_resp.json()["id"]

    # Invalid batch dates (expiry <= mfg)
    bad_batch = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-BAD-1",
            "medicine_id": med_id,
            "quantity": 100,
            "manufactured_on": "2026-05-10",
            "expires_on": "2026-05-01",
        },
        headers=auth_headers(users_by_role[UserRole.logistics]),
    )
    assert bad_batch.status_code == 422

    # Valid batch
    batch_resp = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-EAST-001",
            "medicine_id": med_id,
            "quantity": 500,
            "manufactured_on": "2026-01-01",
            "expires_on": "2027-01-01",
        },
        headers=auth_headers(users_by_role[UserRole.logistics]),
    )
    assert batch_resp.status_code == 201
    assert batch_resp.json()["batch_code"] == "BATCH-EAST-001"

    # Deleting medicine with dependent batch returns 409
    del_med = client.delete(
        f"/api/v1/medicines/{med_id}",
        headers=auth_headers(users_by_role[UserRole.admin]),
    )
    assert del_med.status_code == 409


def test_create_batch_rolls_back_if_create_qr_fails(
    client: TestClient,
    db_session: Session,
    users_by_role: dict[UserRole, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    med_resp = client.post(
        "/api/v1/medicines",
        json={"name": "Rollback Med", "min_temp_c": 2.0, "max_temp_c": 8.0},
        headers=auth_headers(users_by_role[UserRole.admin]),
    )
    med_id = med_resp.json()["id"]

    import app.modules.traceability.service as trace_svc

    def _boom(*_args, **_kwargs):
        raise RuntimeError("QR generation failed")

    monkeypatch.setattr(trace_svc, "create_qr", _boom)

    with pytest.raises(RuntimeError, match="QR generation failed"):
        client.post(
            "/api/v1/batches",
            json={
                "batch_code": "BATCH-ROLLBACK-1",
                "medicine_id": med_id,
                "quantity": 50,
                "manufactured_on": "2026-01-01",
                "expires_on": "2027-01-01",
            },
            headers=auth_headers(users_by_role[UserRole.admin]),
        )

    assert db_session.query(Batch).filter(Batch.batch_code == "BATCH-ROLLBACK-1").first() is None


def test_patch_null_on_required_fields_returns_422(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    admin_headers = auth_headers(users_by_role[UserRole.admin])
    med = client.post(
        "/api/v1/medicines",
        json={"name": "NullPatch Med", "min_temp_c": 2.0, "max_temp_c": 8.0},
        headers=admin_headers,
    ).json()
    resp = client.patch(
        f"/api/v1/medicines/{med['id']}",
        json={"min_temp_c": None},
        headers=admin_headers,
    )
    assert resp.status_code == 422
