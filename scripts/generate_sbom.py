"""Generate a strict dependency SBOM for release builds."""

from __future__ import annotations

import argparse
import ast
import json
import platform
import re
import subprocess
from importlib import metadata
from pathlib import Path
from typing import Any, Dict, Iterable, List

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised on Python 3.9/3.10
    tomllib = None


class DependencyResolutionError(RuntimeError):
    """Raised when a dependency cannot be resolved in strict SBOM mode."""


def build_sbom(pyproject_path: Path, strict: bool = True) -> Dict[str, Any]:
    project = _load_project(pyproject_path)
    dependencies = project.get("dependencies", [])
    unresolved: List[str] = []
    components = []

    for requirement in dependencies:
        package_name = _requirement_name(requirement)
        try:
            version = metadata.version(package_name)
        except metadata.PackageNotFoundError:
            unresolved.append(package_name)
            continue
        components.append(
            {
                "name": package_name,
                "version": version,
                "requirement": requirement,
                "type": "library",
            }
        )

    if strict and unresolved:
        missing = ", ".join(unresolved)
        raise DependencyResolutionError(f"Unresolved dependencies: {missing}")

    return {
        "bomFormat": "AgentOrchestration-SBOM",
        "specVersion": "1.0",
        "metadata": {
            "project": {
                "name": project.get("name", "agent-orchestrator"),
                "version": project.get("version", "0.0.0"),
            },
            "target_platform": _target_platform(),
            "package_manager": _package_manager_metadata(),
            "strict": strict,
            "unresolved_dependencies": unresolved,
        },
        "components": components,
    }


def _load_project(pyproject_path: Path) -> Dict[str, Any]:
    raw = pyproject_path.read_text()
    if tomllib is not None:
        return tomllib.loads(raw).get("project", {})

    project: Dict[str, Any] = {}
    project_match = re.search(r"(?ms)^\[project\]\s*(.*?)(?:^\[|\Z)", raw)
    if not project_match:
        return project
    body = project_match.group(1)
    for key in ("name", "version"):
        match = re.search(rf'(?m)^{key}\s*=\s*"([^"]*)"', body)
        if match:
            project[key] = match.group(1)
    deps_match = re.search(r"(?ms)^dependencies\s*=\s*(\[.*?\])", body)
    if deps_match:
        project["dependencies"] = ast.literal_eval(deps_match.group(1))
    return project


def _requirement_name(requirement: str) -> str:
    match = re.match(r"\s*([A-Za-z0-9_.-]+)", requirement)
    if not match:
        raise DependencyResolutionError(f"Invalid dependency requirement: {requirement}")
    return match.group(1).replace("_", "-").lower()


def _target_platform() -> str:
    return f"{platform.system().lower()}-{platform.machine().lower()}-python-{platform.python_version()}"


def _package_manager_metadata() -> Dict[str, str]:
    return {"name": "uv", "version": _command_version(("uv", "--version"))}


def _command_version(command: Iterable[str]) -> str:
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return "unknown"
    return result.stdout.strip() or "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a strict release SBOM")
    parser.add_argument("--pyproject", type=Path, default=Path("pyproject.toml"))
    parser.add_argument("--output", type=Path, default=Path("sbom.json"))
    parser.add_argument("--strict", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()

    try:
        sbom = build_sbom(args.pyproject, strict=args.strict)
    except DependencyResolutionError as exc:
        print(str(exc))
        return 1

    args.output.write_text(json.dumps(sbom, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
