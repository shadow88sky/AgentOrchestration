"""Tests for agent sandbox resource limits."""

import pytest

from src.agent.sandbox import ResourceLimits
from src.common.config import Config


def test_resource_limits_reject_invalid_config_values() -> None:
    config = Config()

    for key, value in (
        ("sandbox.cpu_time", -1),
        ("sandbox.memory_mb", 0),
        ("sandbox.disk_mb", "large"),
    ):
        config.set(key, value)

        with pytest.raises(ValueError, match=key):
            ResourceLimits.from_config(config)

        config = Config()


def test_resource_limits_parse_positive_numeric_config_values() -> None:
    config = Config()
    config.set("sandbox.cpu_time", "90")
    config.set("sandbox.memory_mb", "1024")
    config.set("sandbox.disk_mb", 250)

    limits = ResourceLimits.from_config(config)

    assert limits.cpu_time == 90
    assert limits.memory_mb == 1024
    assert limits.disk_mb == 250
