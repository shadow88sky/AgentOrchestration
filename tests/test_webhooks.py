import pytest

from src.common.webhooks import WebhookRegistry, WebhookValidationError


def test_subscription_create_rejects_event_type_outside_allowlist():
    registry = WebhookRegistry(allowed_event_types={"workflow.completed"})

    with pytest.raises(WebhookValidationError, match="event_type"):
        registry.create_subscription(
            workspace_id="workspace-a",
            endpoint_url="https://hooks.example.test/ao",
            event_types=["workflow.completed", "agent.secret_dumped"],
        )

    assert registry.subscriptions_for_workspace("workspace-a") == []


def test_delivery_uses_workspace_enabled_and_active_endpoint_only():
    registry = WebhookRegistry(allowed_event_types={"workflow.completed"})
    allowed = registry.create_subscription(
        workspace_id="workspace-a",
        endpoint_url="https://hooks.example.test/a",
        event_types=["workflow.completed"],
    )
    disabled = registry.create_subscription(
        workspace_id="workspace-a",
        endpoint_url="https://hooks.example.test/disabled",
        event_types=["workflow.completed"],
    )
    other_workspace = registry.create_subscription(
        workspace_id="workspace-b",
        endpoint_url="https://hooks.example.test/b",
        event_types=["workflow.completed"],
    )
    registry.disable_subscription(disabled.id)
    registry.rotate_secret(other_workspace.id)

    delivered = []
    records = registry.deliver_event(
        workspace_id="workspace-a",
        event_type="workflow.completed",
        event_id="evt-1",
        payload={"workflow_id": "wf-1", "_internal_trace": "do-not-send"},
        callback=lambda subscription, payload: delivered.append((subscription.id, payload)),
    )

    assert [record.subscription_id for record in records] == [allowed.id]
    assert delivered == [(allowed.id, {"workflow_id": "wf-1"})]


def test_retry_delivery_is_idempotent_after_success():
    registry = WebhookRegistry(allowed_event_types={"workflow.completed"})
    subscription = registry.create_subscription(
        workspace_id="workspace-a",
        endpoint_url="https://hooks.example.test/a",
        event_types=["workflow.completed"],
    )

    calls = []
    first = registry.deliver_event(
        workspace_id="workspace-a",
        event_type="workflow.completed",
        event_id="evt-2",
        payload={"workflow_id": "wf-2"},
        callback=lambda sub, payload: calls.append(sub.id),
    )[0]
    retry = registry.retry_delivery(
        first.id,
        callback=lambda sub, payload: calls.append(sub.id),
    )

    assert retry.id == first.id
    assert retry.success is True
    assert calls == [subscription.id]


def test_rejected_delivery_records_reason_without_dispatching():
    registry = WebhookRegistry(allowed_event_types={"workflow.completed"})
    subscription = registry.create_subscription(
        workspace_id="workspace-a",
        endpoint_url="https://hooks.example.test/a",
        event_types=["workflow.completed"],
    )

    records = registry.deliver_event(
        workspace_id="workspace-a",
        event_type="workflow.failed",
        event_id="evt-3",
        payload={"workflow_id": "wf-3"},
        callback=lambda _sub, _payload: pytest.fail("callback should not run"),
    )

    assert records == []
    assert registry.delivery_records(subscription.id) == []
