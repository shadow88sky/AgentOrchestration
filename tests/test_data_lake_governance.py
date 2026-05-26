import pytest

from src.common.data_lake import (
    DataClassificationRegistry,
    DataLakeIngestionPipeline,
    IngestionManifest,
    PolicyViolation,
)


def make_pipeline():
    registry = DataClassificationRegistry()
    registry.approve_destination(
        "ops-lake",
        data_classes={"operational_event", "scheduler_metric"},
        purposes={"reliability", "capacity_planning"},
    )
    return DataLakeIngestionPipeline(registry)


def test_data_lake_write_requires_governance_manifest_fields():
    pipeline = make_pipeline()
    manifest = IngestionManifest(
        purpose="",
        data_class="operational_event",
        owner="platform-team",
        destination="ops-lake",
    )

    with pytest.raises(PolicyViolation) as error:
        pipeline.write(manifest, {"workflow_id": "wf-1"})

    assert str(error.value) == "missing_purpose"


def test_data_lake_write_blocks_unapproved_destination_for_data_class():
    pipeline = make_pipeline()
    manifest = IngestionManifest(
        purpose="reliability",
        data_class="billing_event",
        owner="platform-team",
        destination="ops-lake",
    )

    with pytest.raises(PolicyViolation) as error:
        pipeline.write(manifest, {"invoice_id": "inv-1"})

    assert str(error.value) == "destination_policy_denied"


def test_data_lake_write_blocks_unapproved_purpose_for_destination():
    pipeline = make_pipeline()
    manifest = IngestionManifest(
        purpose="marketing_export",
        data_class="operational_event",
        owner="platform-team",
        destination="ops-lake",
    )

    with pytest.raises(PolicyViolation) as error:
        pipeline.write(manifest, {"workflow_id": "wf-1"})

    assert str(error.value) == "destination_policy_denied"


def test_data_lake_write_records_sanitized_audit_by_purpose_and_owner():
    pipeline = make_pipeline()
    pipeline.write(
        IngestionManifest(
            purpose="reliability",
            data_class="operational_event",
            owner="platform-team",
            destination="ops-lake",
        ),
        {"workflow_id": "wf-1", "secret": "do-not-log"},
    )
    pipeline.write(
        IngestionManifest(
            purpose="capacity_planning",
            data_class="scheduler_metric",
            owner="sre-team",
            destination="ops-lake",
        ),
        {"queue_depth": 3},
    )

    report = pipeline.audit_report()
    assert report == [
        {
            "purpose": "capacity_planning",
            "owner": "sre-team",
            "destination": "ops-lake",
            "data_class": "scheduler_metric",
            "writes": 1,
        },
        {
            "purpose": "reliability",
            "owner": "platform-team",
            "destination": "ops-lake",
            "data_class": "operational_event",
            "writes": 1,
        },
    ]
    assert "do-not-log" not in str(pipeline.audit_records())
