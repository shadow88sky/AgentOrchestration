from src.orchestrator import workflow


def test_merge_parameters_preserves_explicit_false_override():
    defaults = {"enabled": True, "retries": 3, "label": "default"}
    overrides = {"enabled": False, "retries": 0, "label": ""}

    merged = workflow.merge_parameters(defaults, overrides)

    assert merged == {"enabled": False, "retries": 0, "label": ""}


def test_execute_workflow_binds_explicit_false_before_dispatch():
    seen_parameters = {}

    def handler(parameters):
        seen_parameters.update(parameters)

    manager = workflow.WorkflowManager()
    run = manager.create_workflow("parameter merge")
    run.add_step(
        workflow.WorkflowStep(
            "dispatch",
            handler,
            parameters={"enabled": True, "retries": 3},
        )
    )

    executed = manager.execute_workflow(
        run.id,
        parameters={"dispatch": {"enabled": False}},
    )

    assert executed is True
    assert seen_parameters == {"enabled": False, "retries": 3}


def test_execute_workflow_audits_parameter_keys_without_values():
    manager = workflow.WorkflowManager()
    run = manager.create_workflow("parameter audit")
    run.add_step(
        workflow.WorkflowStep(
            "dispatch",
            lambda parameters: parameters,
            parameters={"enabled": True},
        )
    )

    assert manager.execute_workflow(run.id, parameters={"dispatch": {"enabled": False}}) is True

    assert run.audit_records == [
        {
            "event": "workflow.parameters.bound",
            "workflow_id": run.id,
            "step_id": run.steps[0].id,
            "step_name": "dispatch",
            "default_keys": ["enabled"],
            "override_keys": ["enabled"],
            "bound_keys": ["enabled"],
        }
    ]
    assert False not in run.audit_records[0].values()


def test_execute_workflow_defers_parameter_binding_after_lifecycle_changes():
    seen_parameters = {}

    def handler(parameters):
        seen_parameters.update(parameters)

    manager = workflow.WorkflowManager()
    run = manager.create_workflow("parameter lifecycle")
    run.add_step(workflow.WorkflowStep("dispatch", handler, parameters={"enabled": True}))
    run.status = workflow.StepStatus.COMPLETED

    executed = manager.execute_workflow(run.id, parameters={"dispatch": {"enabled": False}})

    assert executed is False
    assert run.status is workflow.StepStatus.COMPLETED
    assert seen_parameters == {}
    assert run.audit_records == [
        {
            "event": "workflow.execution.deferred",
            "workflow_id": run.id,
            "status": "completed",
            "parameter_steps": ["dispatch"],
        }
    ]
