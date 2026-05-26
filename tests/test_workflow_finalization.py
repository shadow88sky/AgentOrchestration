from src.orchestrator.workflow import StepStatus, WorkflowManager


def test_duplicate_terminal_event_preserves_first_outcome():
    manager = WorkflowManager()
    workflow = manager.create_workflow("finalizer")

    first = manager.finalize_workflow(
        workflow.id,
        StepStatus.COMPLETED,
        attempt=1,
        revision=7,
        reason="handler_finished",
    )
    duplicate = manager.finalize_workflow(
        workflow.id,
        StepStatus.FAILED,
        attempt=1,
        revision=7,
        reason="late_error",
    )

    assert first is True
    assert duplicate is False
    assert workflow.status == StepStatus.COMPLETED
    assert workflow.finalized_attempt == 1
    assert workflow.finalized_revision == 7

    records = manager.audit_records()
    assert records[0]["event"] == "workflow_finalized"
    assert records[1]["event"] == "workflow_finalization_ignored"
    assert records[1]["reason"] == "duplicate_terminal_event"
    assert "handler_finished" not in records[1].values()
    assert "late_error" not in records[1].values()


def test_stale_terminal_event_cannot_overwrite_newer_finalization():
    manager = WorkflowManager()
    workflow = manager.create_workflow("finalizer")

    assert manager.finalize_workflow(workflow.id, StepStatus.FAILED, attempt=2, revision=5)
    assert not manager.finalize_workflow(workflow.id, StepStatus.COMPLETED, attempt=1, revision=4)

    assert workflow.status == StepStatus.FAILED
    assert manager.audit_records()[-1]["reason"] == "stale_terminal_event"
