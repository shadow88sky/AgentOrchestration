import importlib.util
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
SCRIPT = ROOT / "scripts" / "verify_release_signatures.py"


def load_verify_module():
    spec = importlib.util.spec_from_file_location("verify_release_signatures", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_release_signing_concurrency_is_tag_scoped_and_non_canceling():
    workflow = yaml.safe_load(WORKFLOW.read_text())

    signing_job = workflow["jobs"]["sign-artifacts"]
    concurrency = signing_job["concurrency"]

    assert concurrency["group"] == "release-signing-${{ github.ref_name }}"
    assert concurrency["cancel-in-progress"] is False


def test_release_summary_fails_when_any_signature_is_missing(tmp_path):
    module = load_verify_module()
    artifact = tmp_path / "agent-orchestrator.tar.gz"
    other_artifact = tmp_path / "checksums.txt"
    artifact.write_text("archive")
    other_artifact.write_text("checksum")
    (tmp_path / "agent-orchestrator.tar.gz.sig").write_text("signature")

    result = module.verify_signatures(tmp_path)

    assert result.ok is False
    assert result.missing == ["checksums.txt.sig"]
    assert result.signed == ["agent-orchestrator.tar.gz"]


def test_release_summary_accepts_complete_signing_state(tmp_path):
    module = load_verify_module()
    artifact = tmp_path / "agent-orchestrator.tar.gz"
    checksum = tmp_path / "checksums.txt"
    artifact.write_text("archive")
    checksum.write_text("checksum")
    (tmp_path / "agent-orchestrator.tar.gz.sig").write_text("signature")
    (tmp_path / "checksums.txt.sig").write_text("signature")

    result = module.verify_signatures(tmp_path)

    assert result.ok is True
    assert result.missing == []
    assert result.signed == ["agent-orchestrator.tar.gz", "checksums.txt"]
