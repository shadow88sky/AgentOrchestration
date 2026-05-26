from fastapi.testclient import TestClient

from src.api.routes import organization_switch_service
from src.api.server import create_app


def auth(session_id: str):
    return {"Authorization": f"Bearer {session_id}"}


class TestOrganizationSwitchCsrf:
    def setup_method(self):
        organization_switch_service.reset()
        self.client = TestClient(create_app())

    def issue_token(self, session_id: str, organization_id: str) -> str:
        response = self.client.post(
            f"/api/v2/organizations/{organization_id}/switch-token",
            headers=auth(session_id),
        )
        assert response.status_code == 200
        return response.json()["csrf_token"]

    def test_switch_requires_csrf_token(self):
        response = self.client.post(
            "/api/v2/organizations/acme/switch",
            headers=auth("session-a"),
        )

        assert response.status_code == 403
        assert response.json()["detail"] == "Missing organization CSRF token"
        assert organization_switch_service.active_organization("session-a") is None

    def test_unauthorized_token_request_is_rejected(self):
        response = self.client.post("/api/v2/organizations/acme/switch-token")

        assert response.status_code == 401
        assert organization_switch_service.active_organization("session-a") is None

    def test_malformed_csrf_token_is_rejected(self):
        response = self.client.post(
            "/api/v2/organizations/acme/switch",
            headers={**auth("session-a"), "x-csrf-token": "not-issued"},
        )

        assert response.status_code == 403
        assert response.json()["detail"] == "Invalid organization CSRF token"
        assert organization_switch_service.active_organization("session-a") is None

    def test_token_switches_only_bound_organization(self):
        token = self.issue_token("session-a", "acme")

        response = self.client.post(
            "/api/v2/organizations/other/switch",
            headers={**auth("session-a"), "x-csrf-token": token},
        )

        assert response.status_code == 403
        assert response.json()["detail"] == "Invalid organization CSRF token"
        assert organization_switch_service.active_organization("session-a") is None

    def test_token_cannot_be_reused_by_stale_session(self):
        token = self.issue_token("session-a", "acme")

        response = self.client.post(
            "/api/v2/organizations/acme/switch",
            headers={**auth("session-b"), "x-csrf-token": token},
        )

        assert response.status_code == 403
        assert response.json()["detail"] == "Invalid organization CSRF token"
        assert organization_switch_service.active_organization("session-b") is None

    def test_bound_token_switches_active_organization(self):
        token = self.issue_token("session-a", "acme")

        response = self.client.post(
            "/api/v2/organizations/acme/switch",
            headers={**auth("session-a"), "x-csrf-token": token},
        )

        assert response.status_code == 200
        assert response.json() == {"active_organization": "acme"}
        assert organization_switch_service.active_organization("session-a") == "acme"
