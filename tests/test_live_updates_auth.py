import time

from fastapi.testclient import TestClient

from src.api.server import create_app
from src.common.live_updates_auth import live_update_auth


def setup_function():
    live_update_auth.reset()


def _client():
    return TestClient(create_app())


def _register(
    token="valid-token",
    *,
    workspace_id="workspace-a",
    role="operator",
    scopes=None,
    expires_at=None,
    revoked=False,
    anonymous=False,
):
    live_update_auth.register_token(
        token,
        principal_id="user-1",
        workspace_id=workspace_id,
        role=role,
        scopes=set(scopes or {"live_updates:mint"}),
        expires_at=expires_at if expires_at is not None else time.time() + 300,
        revoked=revoked,
        anonymous=anonymous,
    )
    return token


def test_live_update_token_requires_credentials():
    response = _client().post(
        "/api/v2/live-updates/token",
        json={"workspace_id": "workspace-a"},
    )

    assert response.status_code == 401
    assert live_update_auth.audit_records()[-1]["reason"] == "missing_credentials"


def test_live_update_token_rejects_stale_revoked_anonymous_and_wrong_workspace():
    client = _client()
    cases = [
        ("expired", {"expires_at": time.time() - 1}, "expired"),
        ("revoked", {"revoked": True}, "revoked"),
        ("anonymous", {"anonymous": True}, "anonymous"),
        ("wrong-workspace", {"workspace_id": "workspace-b"}, "workspace_mismatch"),
    ]

    for token, options, reason in cases:
        _register(token, **options)
        response = client.post(
            "/api/v2/live-updates/token",
            json={"workspace_id": "workspace-a"},
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 403
        assert response.json()["detail"] == reason


def test_live_update_token_rejects_missing_scope_and_role():
    client = _client()
    _register("viewer-token", role="viewer", scopes={"live_updates:mint"})
    _register("missing-scope", role="operator", scopes={"agents:read"})

    viewer = client.post(
        "/api/v2/live-updates/token",
        json={"workspace_id": "workspace-a"},
        headers={"Authorization": "Bearer viewer-token"},
    )
    missing_scope = client.post(
        "/api/v2/live-updates/token",
        json={"workspace_id": "workspace-a"},
        headers={"Authorization": "Bearer missing-scope"},
    )

    assert viewer.status_code == 403
    assert viewer.json()["detail"] == "insufficient_role"
    assert missing_scope.status_code == 403
    assert missing_scope.json()["detail"] == "missing_scope"


def test_live_update_token_mints_for_bearer_and_session_cookie_clients():
    client = _client()
    _register("bearer-token")
    _register("session-token")

    bearer = client.post(
        "/api/v2/live-updates/token",
        json={"workspace_id": "workspace-a"},
        headers={"Authorization": "Bearer bearer-token"},
    )
    client.cookies.set("ao_session", "session-token")
    session = client.post(
        "/api/v2/live-updates/token",
        json={"workspace_id": "workspace-a"},
    )

    assert bearer.status_code == 200
    assert bearer.json()["token_type"] == "websocket"
    assert bearer.json()["workspace_id"] == "workspace-a"
    assert bearer.json()["token"]
    assert session.status_code == 200
    assert session.json()["token"]
    assert session.json()["token"] != bearer.json()["token"]
