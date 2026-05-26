from fastapi.testclient import TestClient

from src.agent import AgentRegistry
from src.api import routes
from src.api.server import create_app


AUTH_HEADERS = {"Authorization": "Bearer test-token"}


def make_client():
    routes.registry = AgentRegistry()
    return TestClient(create_app()), routes.registry


def test_batch_config_update_applies_all_authorized_updates():
    client, registry = make_client()
    first_id = registry.register("alpha", "worker", {"retries": 1})
    second_id = registry.register("beta", "worker", {"retries": 1})

    response = client.patch(
        "/api/v2/agents/config/batch",
        headers=AUTH_HEADERS,
        json={
            "updates": [
                {"agent_id": first_id, "config": {"retries": 2}},
                {"agent_id": second_id, "config": {"timeout": 30}},
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "updated"
    assert registry.get(first_id)["config"] == {"retries": 2}
    assert registry.get(second_id)["config"] == {"timeout": 30}


def test_batch_config_update_requires_authorization_before_mutation():
    client, registry = make_client()
    agent_id = registry.register("alpha", "worker", {"retries": 1})

    response = client.patch(
        "/api/v2/agents/config/batch",
        json={"updates": [{"agent_id": agent_id, "config": {"retries": 9}}]},
    )

    assert response.status_code == 401
    assert registry.get(agent_id)["config"] == {"retries": 1}


def test_batch_config_update_fails_closed_without_partial_success():
    client, registry = make_client()
    first_id = registry.register("alpha", "worker", {"retries": 1})
    second_id = registry.register("beta", "worker", {"retries": 1})

    response = client.patch(
        "/api/v2/agents/config/batch",
        headers=AUTH_HEADERS,
        json={
            "updates": [
                {"agent_id": first_id, "config": {"retries": 2}},
                {"agent_id": "missing-agent", "config": {"retries": 3}},
                {"agent_id": second_id, "config": {"timeout": 30}},
            ]
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Agent not found: missing-agent"
    assert registry.get(first_id)["config"] == {"retries": 1}
    assert registry.get(second_id)["config"] == {"retries": 1}


def test_batch_config_update_rejects_malformed_payload_before_mutation():
    client, registry = make_client()
    agent_id = registry.register("alpha", "worker", {"retries": 1})

    response = client.patch(
        "/api/v2/agents/config/batch",
        headers=AUTH_HEADERS,
        json={"updates": [{"agent_id": agent_id, "config": "not-an-object"}]},
    )

    assert response.status_code == 422
    assert registry.get(agent_id)["config"] == {"retries": 1}
