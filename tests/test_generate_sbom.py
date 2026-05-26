"""Tests for strict SBOM generation."""

import json

import pytest

from scripts.generate_sbom import DependencyResolutionError, build_sbom


def test_strict_sbom_fails_on_unresolved_dependency(tmp_path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[project]\nname = "demo"\nversion = "1.0.0"\n'
        'dependencies = ["definitely-missing-ao-package>=1.0"]\n'
    )

    with pytest.raises(DependencyResolutionError, match="definitely-missing-ao-package"):
        build_sbom(pyproject, strict=True)


def test_sbom_includes_platform_and_package_manager_metadata(tmp_path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "demo"\nversion = "1.0.0"\ndependencies = []\n')

    sbom = build_sbom(pyproject, strict=True)

    assert sbom["metadata"]["target_platform"]
    assert sbom["metadata"]["package_manager"]["name"] == "uv"
    assert "version" in sbom["metadata"]["package_manager"]
    json.dumps(sbom)
