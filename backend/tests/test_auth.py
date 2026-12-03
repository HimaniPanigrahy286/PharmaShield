from fastapi.testclient import TestClient

from app.db.enums import UserRole
from app.modules.users.models import User
from tests.conftest import auth_headers


def test_public_register_forces_hospital_role(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "City Hospital",
            "email": "city@hospital.org",
            "password": "Password123!",
            "role": "admin",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["role"] == "hospital"
    assert data["email"] == "city@hospital.org"


def test_login_and_me(client: TestClient, users_by_role: dict[UserRole, User]) -> None:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "logistics@pharmashield.in", "password": "Secret123!"},
    )
    assert resp.status_code == 200
    token_data = resp.json()
    assert token_data["token_type"] == "bearer"
    assert token_data["role"] == "logistics"

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "logistics@pharmashield.in"


def test_users_admin_only(client: TestClient, users_by_role: dict[UserRole, User]) -> None:
    resp = client.get("/api/v1/users", headers=auth_headers(users_by_role[UserRole.logistics]))
    assert resp.status_code == 403

    admin_resp = client.get("/api/v1/users", headers=auth_headers(users_by_role[UserRole.admin]))
    assert admin_resp.status_code == 200
    assert len(admin_resp.json()) == 4


def test_register_with_invalid_token_returns_401(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bad Caller",
            "email": "badcaller@hospital.org",
            "password": "Password123!",
            "role": "admin",
        },
        headers={"Authorization": "Bearer garbage.token.value"},
    )
    assert resp.status_code == 401


def test_login_rate_limiter_keyed_by_email_and_forwarded_ip(
    client: TestClient, users_by_role: dict[UserRole, User], monkeypatch
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "TRUST_PROXY", True)

    for _ in range(settings.LOGIN_RATE_LIMIT_MAX):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "logistics@pharmashield.in", "password": "wrong"},
            headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"},
        )
        assert r.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "logistics@pharmashield.in", "password": "Secret123!"},
        headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"},
    )
    assert blocked.status_code == 429

    # Different email behind the same proxy IP is NOT locked out
    other = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@pharmashield.in", "password": "Secret123!"},
        headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"},
    )
    assert other.status_code == 200


def test_login_rate_limiter_ignores_spoofed_header_when_untrusted(
    client: TestClient, users_by_role: dict[UserRole, User], monkeypatch
) -> None:
    from app.core.config import settings

    monkeypatch.setattr(settings, "TRUST_PROXY", False)

    for i in range(settings.LOGIN_RATE_LIMIT_MAX):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "logistics@pharmashield.in", "password": "wrong"},
            headers={"X-Forwarded-For": f"198.51.100.{i}"},
        )
        assert r.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "logistics@pharmashield.in", "password": "Secret123!"},
        headers={"X-Forwarded-For": "198.51.100.250"},
    )
    assert blocked.status_code == 429


def test_expired_jwt_rejected_and_admin_user_patch_and_audit(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    from datetime import timedelta
    from app.core.security import create_access_token

    admin = users_by_role[UserRole.admin]
    hospital = users_by_role[UserRole.hospital]

    expired = create_access_token(sub=admin.id, role="admin", expires_delta=timedelta(minutes=-5))
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401

    admin_headers = auth_headers(admin)
    # Admin cannot demote self
    self_demote = client.patch(
        f"/api/v1/users/{admin.id}",
        json={"role": "hospital"},
        headers=admin_headers,
    )
    assert self_demote.status_code == 409

    # Admin promotes hospital user to quality and audit log records it
    promote = client.patch(
        f"/api/v1/users/{hospital.id}",
        json={"role": "quality"},
        headers=admin_headers,
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "quality"

    audit_resp = client.get("/api/v1/audit", headers=admin_headers)
    assert audit_resp.status_code == 200
    assert any(row["action"] == "user_updated" for row in audit_resp.json())


def test_email_case_normalization_on_register_and_login(client: TestClient) -> None:
    r1 = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Case User",
            "email": "Test@Example.com",
            "password": "Password123!",
        },
    )
    assert r1.status_code == 201
    assert r1.json()["email"] == "test@example.com"

    r2 = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Case User Dup",
            "email": "test@example.com",
            "password": "Password123!",
        },
    )
    assert r2.status_code == 422

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "TEST@EXAMPLE.COM", "password": "Password123!"},
    )
    assert login_resp.status_code == 200


def test_login_unknown_email_and_wrong_password_identical_response(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@pharmashield.in", "password": "Password123!"},
    )
    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "logistics@pharmashield.in", "password": "WrongPassword123!"},
    )
    assert unknown.status_code == 401
    assert wrong_pw.status_code == 401
    assert unknown.json() == wrong_pw.json()


def test_cors_allows_configured_origin_and_blocks_evil_origin(client: TestClient) -> None:
    evil = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in evil.headers

    good = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert good.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_audit_logs_cover_writes_and_never_store_secrets(
    client: TestClient, users_by_role: dict[UserRole, User]
) -> None:
    admin = users_by_role[UserRole.admin]
    admin_headers = auth_headers(admin)

    client.post(
        "/api/v1/auth/login",
        json={"email": "logistics@pharmashield.in", "password": "Secret123!"},
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "logistics@pharmashield.in", "password": "WrongSecretPassword!"},
    )
    med = client.post(
        "/api/v1/medicines",
        json={"name": "AuditMed", "min_temp_c": 2.0, "max_temp_c": 8.0},
        headers=admin_headers,
    ).json()
    client.patch(
        f"/api/v1/medicines/{med['id']}",
        json={"manufacturer": "AuditCorp"},
        headers=admin_headers,
    )

    logs = client.get("/api/v1/audit", headers=admin_headers).json()
    actions = {row["action"] for row in logs}
    assert {"auth.login", "auth.login_failed", "medicine.create", "medicine.update"}.issubset(actions)
    serialized = str(logs)
    assert "Secret123!" not in serialized
    assert "WrongSecretPassword!" not in serialized
