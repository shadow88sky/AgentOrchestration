import pytest

from src.release.image_targets import (
    ReleaseImageTargetError,
    parse_allowed_namespaces,
    validate_release_image_target,
)


def test_release_image_target_rejects_unapproved_namespace_before_push():
    allowed = parse_allowed_namespaces("ghcr.io/orchestration-agent")

    with pytest.raises(ReleaseImageTargetError, match="namespace"):
        validate_release_image_target(
            "ghcr.io/shadow88sky/agent-orchestrator:v1.2.3",
            allowed_namespaces=allowed,
        )


def test_release_image_target_rejects_unapproved_registry_host():
    allowed = parse_allowed_namespaces("ghcr.io/orchestration-agent")

    with pytest.raises(ReleaseImageTargetError, match="registry"):
        validate_release_image_target(
            "docker.io/orchestration-agent/agent-orchestrator:v1.2.3",
            allowed_namespaces=allowed,
        )


def test_release_image_target_rejects_invalid_tag_before_namespace_summary():
    allowed = parse_allowed_namespaces("ghcr.io/orchestration-agent")

    with pytest.raises(ReleaseImageTargetError, match="tag"):
        validate_release_image_target(
            "ghcr.io/orchestration-agent/agent-orchestrator:latest",
            allowed_namespaces=allowed,
        )


def test_release_image_target_returns_safe_approved_summary():
    allowed = parse_allowed_namespaces(
        "ghcr.io/orchestration-agent,registry.example.com/agent-platform/releases"
    )

    target = validate_release_image_target(
        "registry.example.com/agent-platform/releases/runner:v2.4.1",
        allowed_namespaces=allowed,
    )

    assert target.registry == "registry.example.com"
    assert target.namespace == "agent-platform/releases"
    assert target.image == "runner"
    assert target.tag == "v2.4.1"
    assert target.summary() == (
        "approved release image target: "
        "registry.example.com/agent-platform/releases/runner:v2.4.1"
    )
