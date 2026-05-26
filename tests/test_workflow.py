from src.orchestrator.workflow import StepStatus, WorkflowManager, WorkflowStep


def test_deleted_workflow_stops_polling_before_next_step():
    manager = WorkflowManager()
    workflow = manager.create_workflow("cleanup race")
    calls = []

    def delete_during_poll():
        calls.append("delete")
        assert manager.delete_workflow(workflow.id)

    def stale_poll():
        calls.append("stale")

    first = WorkflowStep("delete", delete_during_poll)
    second = WorkflowStep("stale", stale_poll)
    workflow.add_step(first).add_step(second)

    assert manager.execute_workflow(workflow.id) is False

    assert calls == ["delete"]
    assert manager.get_workflow(workflow.id) is None
    assert first.status == StepStatus.COMPLETED
    assert second.status == StepStatus.PENDING
    assert manager.audit_records() == [
        {
            "event": "workflow_poll_stopped",
            "workflow_id": workflow.id,
            "step_id": second.id,
            "reason": "workflow_deleted",
        }
    ]
