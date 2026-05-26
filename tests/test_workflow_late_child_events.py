from src.orchestrator.workflow import StepStatus, Workflow, WorkflowManager, WorkflowStep


def _ok():
    return "ok"


def test_late_child_success_does_not_clear_parent_failure():
    workflow = Workflow("parent")
    failed_child = WorkflowStep("failed-child", _ok)
    late_child = WorkflowStep("late-child", _ok)
    workflow.add_step(failed_child).add_step(late_child)

    attempt = workflow.begin_attempt()
    revision = workflow.revision

    assert workflow.apply_child_event(
        failed_child.id,
        StepStatus.FAILED,
        attempt=attempt,
        revision=revision,
        error="boom",
    )
    failed_revision = workflow.revision

    assert workflow.status == StepStatus.FAILED
    assert not workflow.apply_child_event(
        late_child.id,
        StepStatus.COMPLETED,
        attempt=attempt,
        revision=failed_revision,
        result="late success",
    )

    assert workflow.status == StepStatus.FAILED
    assert failed_child.status == StepStatus.FAILED
    assert failed_child.error == "boom"
    assert late_child.status == StepStatus.PENDING
    assert late_child.result is None
    assert workflow.audit_records[-1] == {
        "event": "child_transition_rejected",
        "step_id": late_child.id,
        "requested_status": "completed",
        "attempt": attempt,
        "revision": failed_revision,
        "reason": "parent_failed",
    }


def test_stale_child_event_is_rejected_without_mutating_state():
    workflow = Workflow("parent")
    child = WorkflowStep("child", _ok)
    workflow.add_step(child)

    attempt = workflow.begin_attempt()
    stale_revision = workflow.revision - 1

    assert not workflow.apply_child_event(
        child.id,
        StepStatus.COMPLETED,
        attempt=attempt,
        revision=stale_revision,
        result="stale",
    )

    assert workflow.status == StepStatus.RUNNING
    assert child.status == StepStatus.PENDING
    assert child.result is None
    assert workflow.audit_records[-1]["reason"] == "stale_revision"


def test_empty_workflow_execution_still_completes():
    manager = WorkflowManager()
    workflow = manager.create_workflow("empty")

    assert manager.execute_workflow(workflow.id)
    assert workflow.status == StepStatus.COMPLETED
