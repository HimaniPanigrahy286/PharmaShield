from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import threading

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.core.security import create_access_token
from app.db.enums import AlertType, UserRole
from app.modules.alerts.rules import excursion_alert
from app.modules.alerts.service import create_alert
from app.modules.users.models import User
from tests.conftest import auth_headers


def _create_batch(client: TestClient, admin: User) -> int:
    med = client.post(
        "/api/v1/medicines",
        json={"name": "Biologic A", "min_temp_c": 2.0, "max_temp_c": 8.0},
        headers=auth_headers(admin),
    ).json()
    batch = client.post(
        "/api/v1/batches",
        json={
            "batch_code": "BATCH-SHP-1",
            "medicine_id": med["id"],
            "quantity": 100,
            "manufactured_on": "2026-01-01",
            "expires_on": "2027-01-01",
        },
        headers=auth_headers(admin),
    ).json()
    return batch["id"]


def test_create_filter_and_status_change_shipment(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    admin = users_by_role[UserRole.admin]
    logistics = users_by_role[UserRole.logistics]
    batch_id = _create_batch(client, admin)

    resp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Bhubaneswar Hub",
            "source_lat": 20.2961,
            "source_lng": 85.8245,
            "dest_name": "Kolkata Hospital",
            "dest_lat": 22.5726,
            "dest_lng": 88.3639,
            "vehicle_number": "OD-02-AB-1234",
        },
        headers=auth_headers(logistics),
    )
    assert resp.status_code == 201
    shp = resp.json()
    assert shp["shipment_code"].startswith("SHP-")
    assert shp["distance_km"] > 0
    assert shp["planned_duration_min"] > 0
    assert shp["status"] == "created"

    # Weather logs should have been populated by SHIPMENT_CREATED subscriber
    weather_resp = client.get(f"/api/v1/weather/{shp['id']}", headers=auth_headers(logistics))
    assert weather_resp.status_code == 200
    assert len(weather_resp.json()) == 3

    # Filter by search query
    list_resp = client.get("/api/v1/shipments?q=Bhubaneswar", headers=auth_headers(admin))
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # Status change
    status_resp = client.post(
        f"/api/v1/shipments/{shp['id']}/status",
        json={"status": "in_transit"},
        headers=auth_headers(logistics),
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "in_transit"

    # Dashboard summary reflects active shipment
    dash = client.get("/api/v1/dashboard/summary", headers=auth_headers(admin))
    assert dash.status_code == 200
    assert dash.json()["total_shipments"] == 1
    assert dash.json()["active_shipments"] == 1

    # Tracking update past threshold triggers delayed status + alert
    late_eta = datetime.fromisoformat(shp["original_eta"].replace("Z", "+00:00")) + timedelta(minutes=60)
    track_resp = client.post(
        f"/api/v1/shipments/{shp['id']}/tracking",
        json={
            "current_lat": 21.5,
            "current_lng": 87.0,
            "location_name": "Balasore",
            "eta": late_eta.isoformat(),
        },
        headers=auth_headers(logistics),
    )
    assert track_resp.status_code == 201

    detail = client.get(f"/api/v1/shipments/{shp['id']}", headers=auth_headers(logistics)).json()
    assert detail["status"] == "delayed"

    alerts = client.get("/api/v1/alerts?unread_only=true", headers=auth_headers(admin)).json()
    assert len(alerts) == 1
    assert alerts[0]["type"] == "delay"

    # Second tracking update in the same 60-min bucket should dedupe (still 1 alert)
    late_eta_2 = datetime.fromisoformat(shp["original_eta"].replace("Z", "+00:00")) + timedelta(minutes=75)
    client.post(
        f"/api/v1/shipments/{shp['id']}/tracking",
        json={"eta": late_eta_2.isoformat()},
        headers=auth_headers(logistics),
    )
    alerts_after = client.get("/api/v1/alerts?unread_only=true", headers=auth_headers(admin)).json()
    assert len(alerts_after) == 1

    # Transition to delivered, then verify further status changes and tracking updates return 409
    deliv_resp = client.post(
        f"/api/v1/shipments/{shp['id']}/status",
        json={"status": "delivered"},
        headers=auth_headers(logistics),
    )
    assert deliv_resp.status_code == 200
    assert deliv_resp.json()["delivered_at"] is not None

    bad_status = client.post(
        f"/api/v1/shipments/{shp['id']}/status",
        json={"status": "in_transit"},
        headers=auth_headers(logistics),
    )
    assert bad_status.status_code == 409

    bad_track = client.post(
        f"/api/v1/shipments/{shp['id']}/tracking",
        json={"eta": late_eta_2.isoformat()},
        headers=auth_headers(logistics),
    )
    assert bad_track.status_code == 409


def test_shipment_eta_before_departure_returns_422(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    admin = users_by_role[UserRole.admin]
    batch_id = _create_batch(client, admin)
    dep = datetime(2026, 12, 3, 14, 0, tzinfo=timezone.utc)
    eta = dep - timedelta(hours=2)
    resp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Cuttack",
            "source_lat": 20.46,
            "source_lng": 85.88,
            "dest_name": "Ranchi",
            "dest_lat": 23.34,
            "dest_lng": 85.31,
            "departure_time": dep.isoformat(),
            "original_eta": eta.isoformat(),
        },
        headers=auth_headers(admin),
    )
    assert resp.status_code == 422


def test_hospital_forbidden_on_operational_endpoints(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    hosp_headers = auth_headers(users_by_role[UserRole.hospital])
    assert client.get("/api/v1/shipments", headers=hosp_headers).status_code == 403
    assert client.get("/api/v1/alerts", headers=hosp_headers).status_code == 403
    assert client.get("/api/v1/dashboard/summary", headers=hosp_headers).status_code == 403
    assert client.get("/api/v1/reports/shipments", headers=hosp_headers).status_code == 403
    assert client.get("/api/v1/routes/1", headers=hosp_headers).status_code == 403
    assert client.get("/api/v1/weather/1", headers=hosp_headers).status_code == 403


def test_logistics_cannot_access_other_logistics_tracking_weather_or_ack_alert(
    client: TestClient, db_session: Session, users_by_role: dict[UserRole, User]
) -> None:
    from app.core.security import hash_password

    admin = users_by_role[UserRole.admin]
    log1 = users_by_role[UserRole.logistics]
    log2 = User(
        full_name="Other Logistics",
        email="logistics2@pharmashield.in",
        password_hash=hash_password("Secret123!"),
        role=UserRole.logistics,
        is_active=True,
    )
    db_session.add(log2)
    db_session.commit()
    db_session.refresh(log2)

    batch_id = _create_batch(client, admin)
    shp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Rourkela",
            "source_lat": 22.26,
            "source_lng": 84.85,
            "dest_name": "Dhanbad",
            "dest_lat": 23.79,
            "dest_lng": 86.43,
        },
        headers=auth_headers(log1),
    ).json()

    alert = create_alert(
        db_session,
        shipment_id=shp["id"],
        type=AlertType.delay,
        severity="medium",
        message="Test alert",
        dedupe_key=f"own-test:{shp['id']}",
    )

    log2_headers = auth_headers(log2)
    assert client.get(f"/api/v1/routes/{shp['id']}", headers=log2_headers).status_code == 403
    assert client.get(f"/api/v1/weather/{shp['id']}", headers=log2_headers).status_code == 403
    assert client.post(f"/api/v1/weather/{shp['id']}/refresh", headers=log2_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/shipments/{shp['id']}/tracking",
            json={"eta": shp["original_eta"]},
            headers=log2_headers,
        ).status_code
        == 403
    )
    assert client.post(f"/api/v1/alerts/{alert.id}/ack", headers=log2_headers).status_code == 403


def test_excursion_alert_uses_started_at_for_dedupe(db_session: Session, users_by_role: dict[UserRole, User]) -> None:
    started = datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)
    exc1 = SimpleNamespace(id=1, type="high", peak_temp_c=11.2, duration_minutes=None, started_at=started)
    exc2 = SimpleNamespace(id=99, type="high", peak_temp_c=11.2, duration_minutes=None, started_at=started)
    spec1 = excursion_alert(exc1, shipment_id=42)
    spec2 = excursion_alert(exc2, shipment_id=42)
    assert spec1["type"] == AlertType.high_temp
    assert "ongoing" in spec1["message"]
    assert spec1["dedupe_key"] == spec2["dedupe_key"]


def test_websocket_auth_and_sync_broadcast(
    client: TestClient, db_session: Session, users_by_role: dict[UserRole, User]
) -> None:
    admin = users_by_role[UserRole.admin]
    batch_id = _create_batch(client, admin)
    shp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Patna",
            "source_lat": 25.59,
            "source_lng": 85.13,
            "dest_name": "Gaya",
            "dest_lat": 24.79,
            "dest_lng": 85.0,
        },
        headers=auth_headers(admin),
    ).json()

    # Inactive/nonexistent user token rejected with 1008
    bad_token = create_access_token(sub=999999, role="admin")
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws/alerts?token={bad_token}"):
            pass
    assert exc_info.value.code == 1008

    # Valid user receives alert broadcast from a sync worker thread
    good_token = create_access_token(sub=admin.id, role=admin.role.value)
    with client.websocket_connect(f"/ws/alerts?token={good_token}") as ws:
        err: list[Exception] = []

        def _worker() -> None:
            import app.db.session as db_sess_mod

            s = db_sess_mod.SessionLocal()
            try:
                create_alert(
                    s,
                    shipment_id=shp["id"],
                    type=AlertType.high_risk,
                    severity="critical",
                    message="Sync thread alert",
                    dedupe_key=f"test-ws:{shp['id']}",
                )
            except Exception as e:
                err.append(e)
            finally:
                s.close()

        t = threading.Thread(target=_worker)
        t.start()
        t.join(timeout=5)
        assert not err
        msg = ws.receive_json()
        assert msg["message"] == "Sync thread alert"
        assert msg["shipment_id"] == shp["id"]


def test_tracking_on_created_shipment_and_ws_no_leak_and_weather_cache(
    client: TestClient,
    db_session: Session,
    users_by_role: dict[UserRole, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.security import hash_password
    import app.integrations.weather_client as wc

    admin = users_by_role[UserRole.admin]
    log1 = users_by_role[UserRole.logistics]
    log2 = User(
        full_name="Logistics Two",
        email="log2ws@pharmashield.in",
        password_hash=hash_password("Secret123!"),
        role=UserRole.logistics,
        is_active=True,
    )
    db_session.add(log2)
    db_session.commit()
    db_session.refresh(log2)

    weather_calls = {"count": 0}
    orig_get_current = wc.get_current

    def _counting_weather(lat: float, lng: float):
        weather_calls["count"] += 1
        return orig_get_current(lat, lng)

    import app.modules.weather.service as ws_mod

    monkeypatch.setattr(ws_mod, "get_current", _counting_weather)

    batch_id = _create_batch(client, admin)
    shp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Bhubaneswar",
            "source_lat": 20.2961,
            "source_lng": 85.8245,
            "dest_name": "Puri",
            "dest_lat": 19.8135,
            "dest_lng": 85.8312,
        },
        headers=auth_headers(log1),
    ).json()
    assert weather_calls["count"] == 3

    # Refreshing weather immediately reuses the 30-min cache (no new external calls)
    ref = client.post(f"/api/v1/weather/{shp['id']}/refresh", headers=auth_headers(log1))
    assert ref.status_code == 201
    assert weather_calls["count"] == 3

    # Tracking update directly on a 'created' shipment transitions created -> in_transit -> delayed
    late_eta = datetime.fromisoformat(shp["original_eta"].replace("Z", "+00:00")) + timedelta(minutes=45)
    t_resp = client.post(
        f"/api/v1/shipments/{shp['id']}/tracking",
        json={"eta": late_eta.isoformat()},
        headers=auth_headers(log1),
    )
    assert t_resp.status_code == 201
    assert client.get(f"/api/v1/shipments/{shp['id']}", headers=auth_headers(log1)).json()["status"] == "delayed"

    # Hospital rejected on WS
    hosp_token = create_access_token(sub=users_by_role[UserRole.hospital].id, role="hospital")
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws/alerts?token={hosp_token}"):
            pass
    assert exc_info.value.code == 1008

    # WS scoping: log1 receives alert for log1's shipment, log2 does NOT
    tok1 = create_access_token(sub=log1.id, role="logistics")
    tok2 = create_access_token(sub=log2.id, role="logistics")
    with client.websocket_connect(f"/ws/alerts?token={tok1}") as ws1, client.websocket_connect(
        f"/ws/alerts?token={tok2}"
    ) as ws2:
        from tests.conftest import TestingSessionLocal

        # Trigger alert for log1's shipment via app.db.session.SessionLocal
        import app.db.session as db_sess_mod

        s = db_sess_mod.SessionLocal()
        try:
            create_alert(
                s,
                shipment_id=shp["id"],
                type=AlertType.high_risk,
                severity="critical",
                message="Scoped alert",
                dedupe_key=f"scoped-ws:{shp['id']}",
            )
        finally:
            s.close()

        received = ws1.receive_json()
        assert received["message"] == "Scoped alert"

        # Now create an alert on a shipment owned by log2 and verify ws2 receives it
        # (proving ws2 never received log1's alert ahead of its own)
        shp2 = client.post(
            "/api/v1/shipments",
            json={
                "batch_id": batch_id,
                "source_name": "Jamshedpur",
                "source_lat": 22.8,
                "source_lng": 86.2,
                "dest_name": "Ranchi",
                "dest_lat": 23.34,
                "dest_lng": 85.31,
            },
            headers=auth_headers(log2),
        ).json()
        s2 = db_sess_mod.SessionLocal()
        try:
            create_alert(
                s2,
                shipment_id=shp2["id"],
                type=AlertType.high_risk,
                severity="critical",
                message="Log2 own alert",
                dedupe_key=f"scoped-ws:{shp2['id']}",
            )
        finally:
            s2.close()

        msg2 = ws2.receive_json()
        assert msg2["message"] == "Log2 own alert"
        assert msg2["shipment_id"] == shp2["id"]


def test_events_handler_exception_isolated_and_sees_committed_row(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    from app.core.events import SHIPMENT_CREATED, subscribe
    import app.db.session as db_sess_mod
    from app.modules.shipments.models import Shipment

    seen_ids: list[int] = []

    def _failing_handler(_payload: dict) -> None:
        raise RuntimeError("boom in subscriber")

    def _reading_handler(payload: dict) -> None:
        s = db_sess_mod.SessionLocal()
        try:
            row = s.get(Shipment, payload["shipment_id"])
            if row is not None:
                seen_ids.append(row.id)
        finally:
            s.close()

    subscribe(SHIPMENT_CREATED, _failing_handler)
    subscribe(SHIPMENT_CREATED, _reading_handler)

    admin = users_by_role[UserRole.admin]
    batch_id = _create_batch(client, admin)
    resp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Siliguri",
            "source_lat": 26.72,
            "source_lng": 88.39,
            "dest_name": "Guwahati",
            "dest_lat": 26.14,
            "dest_lng": 91.73,
        },
        headers=auth_headers(admin),
    )
    assert resp.status_code == 201
    assert resp.json()["id"] in seen_ids


def test_patch_shipment_forbids_protected_fields_and_coordinate_validation(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    admin = users_by_role[UserRole.admin]
    batch_id = _create_batch(client, admin)
    shp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Bhubaneswar",
            "source_lat": 20.2961,
            "source_lng": 85.8245,
            "dest_name": "Kolkata",
            "dest_lat": 22.5726,
            "dest_lng": 88.3639,
        },
        headers=auth_headers(admin),
    ).json()

    assert client.patch(f"/api/v1/shipments/{shp['id']}", json={"status": "delivered"}, headers=auth_headers(admin)).status_code == 422
    assert client.patch(f"/api/v1/shipments/{shp['id']}", json={"created_by": 99}, headers=auth_headers(admin)).status_code == 422
    ok_patch = client.patch(
        f"/api/v1/shipments/{shp['id']}",
        json={"vehicle_number": "OD-01-1234"},
        headers=auth_headers(admin),
    )
    assert ok_patch.status_code == 200
    assert ok_patch.json()["vehicle_number"] == "OD-01-1234"

    # Coordinate range & pair checks on tracking
    assert (
        client.post(
            f"/api/v1/shipments/{shp['id']}/tracking",
            json={"current_lat": 95.0, "current_lng": 85.0, "eta": shp["original_eta"]},
            headers=auth_headers(admin),
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/shipments/{shp['id']}/tracking",
            json={"current_lat": 20.2961, "current_lng": -181.0, "eta": shp["original_eta"]},
            headers=auth_headers(admin),
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/shipments/{shp['id']}/tracking",
            json={"current_lat": 20.2961, "eta": shp["original_eta"]},
            headers=auth_headers(admin),
        ).status_code
        == 422
    )


def test_alert_dedupe_savepoint_and_weather_missing_flag(
    client: TestClient,
    db_session: Session,
    users_by_role: dict[UserRole, User],
) -> None:
    from app.modules.weather.models import WeatherLog
    from app.modules.weather.service import get_weather_summary

    admin = users_by_role[UserRole.admin]
    batch_id = _create_batch(client, admin)
    shp = client.post(
        "/api/v1/shipments",
        json={
            "batch_id": batch_id,
            "source_name": "Bhubaneswar",
            "source_lat": 20.2961,
            "source_lng": 85.8245,
            "dest_name": "Cuttack",
            "dest_lat": 20.4625,
            "dest_lng": 85.8829,
        },
        headers=auth_headers(admin),
    ).json()

    # Savepoint keeps session usable after duplicate alert IntegrityError
    a1 = create_alert(db_session, shp["id"], AlertType.delay, "medium", "dup test", f"sp:{shp['id']}")
    a2 = create_alert(db_session, shp["id"], AlertType.delay, "medium", "dup test", f"sp:{shp['id']}")
    assert a1.id == a2.id
    assert db_session.query(User).count() >= 1

    # Fallback weather rows -> weather_missing=True and None metrics
    summary_est = get_weather_summary(db_session, shp["id"])
    assert summary_est.weather_missing is True
    assert summary_est.ext_temp_max is None

    # Adding one real (non-estimated) weather row -> weather_missing=False
    db_session.add(
        WeatherLog(
            shipment_id=shp["id"],
            lat=20.3,
            lng=85.8,
            point_label="source",
            ext_temp_c=33.2,
            humidity_pct=65.0,
            rainfall_mm=1.2,
            condition="Clouds",
            is_forecast=False,
            is_estimated=False,
        )
    )
    db_session.commit()
    summary_real = get_weather_summary(db_session, shp["id"])
    assert summary_real.weather_missing is False
    assert summary_real.ext_temp_max == 33.2
