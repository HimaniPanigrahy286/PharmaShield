from fastapi.testclient import TestClient

from app.db.base import Base
from app.db.enums import UserRole
from app.modules.users.models import User
from tests.conftest import auth_headers


def test_reports_empty_csv_has_headers_and_role_restrictions(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    # Logistics and hospital cannot access reports
    assert client.get("/api/v1/reports/shipments", headers=auth_headers(users_by_role[UserRole.logistics])).status_code == 403
    assert client.get("/api/v1/reports/shipments", headers=auth_headers(users_by_role[UserRole.hospital])).status_code == 403

    # Admin and quality get CSV with header row even when empty
    for role in (UserRole.admin, UserRole.quality):
        for rtype, expected_header in (
            ("shipments", "shipment_code,batch_id,source_name,dest_name,status"),
            ("delays", "shipment_code,source_name,dest_name,original_eta,current_eta,delay_minutes"),
            ("excursions", "id,shipment_id,type,peak_temp_c,duration_minutes"),
        ):
            resp = client.get(
                f"/api/v1/reports/{rtype}?from=2099-01-01T00:00:00Z&to=2099-01-02T00:00:00Z",
                headers=auth_headers(users_by_role[role]),
            )
            assert resp.status_code == 200
            assert expected_header in resp.text


def test_metadata_contains_expected_himani_tables() -> None:
    expected = {
        "users",
        "medicines",
        "batches",
        "shipments",
        "route_updates",
        "weather_logs",
        "alerts",
        "batch_qr",
        "risk_predictions",
        "quality_reviews",
        "audit_logs",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_csv_formula_injection_sanitized() -> None:
    from app.modules.reports.csv_builder import build_csv

    csv_out = build_csv(
        [{"col1": "=CMD()", "col2": "+1+1", "col3": "-2+3", "col4": "@SUM(A1)"}],
        columns=["col1", "col2", "col3", "col4"],
    )
    assert "'=CMD()" in csv_out
    assert "'+1+1" in csv_out
    assert "'-2+3" in csv_out
    assert "'@SUM(A1)" in csv_out
