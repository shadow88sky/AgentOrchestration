from fastapi.testclient import TestClient

from src.api.routes import run_event_service
from src.api.server import create_app


def auth(tenant: str = "tenant-a"):
    return {"Authorization": f"Bearer {tenant}"}


class CountingRunEventStore:
    def __init__(self):
        self.lookups = 0
        self.events = [
            {"id": f"evt-{idx}", "tenant_id": "tenant-a", "message": f"event {idx}"}
            for idx in range(5)
        ]

    def list_events(self, run_id, tenant_id, offset, limit):
        self.lookups += 1
        return [
            event
            for event in self.events[offset:offset + limit]
            if event["tenant_id"] == tenant_id
        ]


class TestRunEventsApi:
    def setup_method(self):
        self.store = CountingRunEventStore()
        run_event_service.event_store = self.store
        self.client = TestClient(create_app())

    def test_authorized_request_returns_capped_events(self):
        response = self.client.get(
            "/api/v2/runs/run-1/events?offset=1&limit=2",
            headers=auth(),
        )

        assert response.status_code == 200
        assert response.json()["events"] == [
            {"id": "evt-1", "tenant_id": "tenant-a", "message": "event 1"},
            {"id": "evt-2", "tenant_id": "tenant-a", "message": "event 2"},
        ]
        assert self.store.lookups == 1

    def test_unauthorized_request_never_queries_events(self):
        response = self.client.get("/api/v2/runs/run-1/events?offset=0&limit=2")

        assert response.status_code == 401
        assert self.store.lookups == 0

    def test_malformed_pagination_never_queries_events(self):
        response = self.client.get(
            "/api/v2/runs/run-1/events?offset=-1&limit=2",
            headers=auth(),
        )

        assert response.status_code == 400
        assert response.json()["detail"] == "Invalid pagination window"
        assert self.store.lookups == 0

    def test_oversized_pagination_window_never_queries_events(self):
        response = self.client.get(
            "/api/v2/runs/run-1/events?offset=0&limit=501",
            headers=auth(),
        )

        assert response.status_code == 413
        assert response.json()["detail"] == "Pagination window too large"
        assert self.store.lookups == 0
