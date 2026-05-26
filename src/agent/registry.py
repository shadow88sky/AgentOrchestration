"""Agent Registry — Manages agent lifecycle and metadata."""

import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class AgentStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    FAILED = "failed"
    TERMINATED = "terminated"


class PluginDependencyError(Exception):
    """Raised when plugin dependency policy rejects a transition."""


class AgentRegistry:
    def __init__(self, storage_backend: str = "memory"):
        self.storage_backend = storage_backend
        self._agents: Dict[str, Dict[str, Any]] = {}
        self._index: Dict[str, List[str]] = {}
        self._plugins: Dict[str, Dict[str, Any]] = {}
        self._resolution_cache: Dict[str, List[Dict[str, str]]] = {}
        self._audit_records: List[Dict[str, Any]] = []

    def register(self, name: str, agent_type: str, config: Optional[Dict] = None) -> str:
        agent_id = str(uuid.uuid4())
        timestamp = time.time()
        self._agents[agent_id] = {
            "id": agent_id,
            "name": name,
            "type": agent_type,
            "status": AgentStatus.PENDING.value,
            "config": config or {},
            "created_at": timestamp,
            "updated_at": timestamp,
            "version": "1.0.0",
            "metrics": {"tasks_completed": 0, "errors": 0, "uptime": 0},
        }
        group = agent_type.split(".")[0]
        if group not in self._index:
            self._index[group] = []
        self._index[group].append(agent_id)
        return agent_id

    def get(self, agent_id: str) -> Optional[Dict[str, Any]]:
        return self._agents.get(agent_id)

    def list(self, status: Optional[AgentStatus] = None, group: Optional[str] = None) -> List[Dict[str, Any]]:
        agents = self._agents.values()
        if status:
            agents = [a for a in agents if a["status"] == status.value]
        if group:
            agent_ids = self._index.get(group, [])
            agents = [a for a in agents if a["id"] in agent_ids]
        return list(agents)

    def update_status(self, agent_id: str, status: AgentStatus) -> bool:
        if agent_id not in self._agents:
            return False
        self._agents[agent_id]["status"] = status.value
        self._agents[agent_id]["updated_at"] = time.time()
        return True

    def delete(self, agent_id: str) -> bool:
        if agent_id not in self._agents:
            return False
        agent = self._agents.pop(agent_id)
        group = agent["type"].split(".")[0]
        if group in self._index and agent_id in self._index[group]:
            self._index[group].remove(agent_id)
        return True

    def count(self) -> int:
        return len(self._agents)

    def audit_records(self) -> List[Dict[str, Any]]:
        return list(self._audit_records)

    def register_plugin(
        self,
        name: str,
        version: str,
        dependencies: Optional[Dict[str, str]] = None,
    ) -> None:
        previous = self._plugins.get(name)
        candidate = {
            "name": name,
            "version": version,
            "dependencies": dict(dependencies or {}),
        }
        next_plugins = dict(self._plugins)
        next_plugins[name] = candidate

        try:
            self._validate_plugin_dependencies(name, candidate, next_plugins)
            self._validate_dependents(name, next_plugins)
        except PluginDependencyError:
            if previous is not None:
                self._plugins[name] = previous
            else:
                self._plugins.pop(name, None)
            raise

        self._plugins[name] = candidate
        self._invalidate_plugin_cache(name)

    def get_plugin(self, name: str) -> Optional[Dict[str, Any]]:
        plugin = self._plugins.get(name)
        if plugin is None:
            return None
        return {
            "name": plugin["name"],
            "version": plugin["version"],
            "dependencies": dict(plugin["dependencies"]),
        }

    def resolve_plugin_dependencies(self, name: str) -> List[Dict[str, str]]:
        if name in self._resolution_cache:
            return [dict(plugin) for plugin in self._resolution_cache[name]]

        resolved: List[Dict[str, str]] = []
        seen = set()

        def visit(plugin_name: str) -> None:
            if plugin_name in seen:
                return
            plugin = self._plugins.get(plugin_name)
            if plugin is None:
                raise PluginDependencyError("missing_plugin_dependency")
            for dependency, requirement in sorted(plugin["dependencies"].items()):
                dependency_plugin = self._plugins.get(dependency)
                if dependency_plugin is None:
                    self._record_dependency_rejection(plugin_name, dependency, requirement, None, "missing_dependency")
                    raise PluginDependencyError("missing_plugin_dependency")
                if not self._version_satisfies(dependency_plugin["version"], requirement):
                    self._record_dependency_rejection(
                        plugin_name,
                        dependency,
                        requirement,
                        dependency_plugin["version"],
                        "incompatible_version",
                    )
                    raise PluginDependencyError("incompatible_plugin_dependency")
                visit(dependency)
            seen.add(plugin_name)
            resolved.append({"name": plugin["name"], "version": plugin["version"]})

        visit(name)
        self._resolution_cache[name] = [dict(plugin) for plugin in resolved]
        return resolved

    def _validate_plugin_dependencies(
        self,
        plugin_name: str,
        plugin: Dict[str, Any],
        plugins: Dict[str, Dict[str, Any]],
    ) -> None:
        for dependency, requirement in plugin["dependencies"].items():
            dependency_plugin = plugins.get(dependency)
            if dependency_plugin is None:
                self._record_dependency_rejection(plugin_name, dependency, requirement, None, "missing_dependency")
                raise PluginDependencyError("missing_plugin_dependency")
            actual = dependency_plugin["version"]
            if not self._version_satisfies(actual, requirement):
                self._record_dependency_rejection(plugin_name, dependency, requirement, actual, "incompatible_version")
                raise PluginDependencyError("incompatible_plugin_dependency")

    def _validate_dependents(self, changed_plugin: str, plugins: Dict[str, Dict[str, Any]]) -> None:
        for plugin_name, plugin in plugins.items():
            if changed_plugin not in plugin["dependencies"]:
                continue
            requirement = plugin["dependencies"][changed_plugin]
            actual = plugins[changed_plugin]["version"]
            if not self._version_satisfies(actual, requirement):
                self._record_dependency_rejection(
                    plugin_name,
                    changed_plugin,
                    requirement,
                    actual,
                    "incompatible_version",
                )
                raise PluginDependencyError("incompatible_plugin_dependency")

    def _invalidate_plugin_cache(self, changed_plugin: str) -> None:
        affected = [
            plugin_name
            for plugin_name, cached in self._resolution_cache.items()
            if any(entry["name"] == changed_plugin for entry in cached)
        ]
        for plugin_name in affected:
            self._resolution_cache.pop(plugin_name, None)
        if affected:
            self._audit_records.append({
                "event": "plugin_dependency_cache_invalidated",
                "plugin": changed_plugin,
                "affected": sorted(affected),
            })

    def _record_dependency_rejection(
        self,
        plugin: str,
        dependency: str,
        required: str,
        actual: Optional[str],
        reason: str,
    ) -> None:
        self._audit_records.append({
            "event": "plugin_dependency_rejected",
            "plugin": plugin,
            "dependency": dependency,
            "required": required,
            "actual": actual,
            "reason": reason,
        })

    def _version_satisfies(self, actual: str, requirement: str) -> bool:
        operators = (">=", "<=", "==", ">", "<")
        operator = "=="
        expected = requirement
        for candidate in operators:
            if requirement.startswith(candidate):
                operator = candidate
                expected = requirement[len(candidate):]
                break

        actual_tuple = self._parse_version(actual)
        expected_tuple = self._parse_version(expected)
        if operator == ">=":
            return actual_tuple >= expected_tuple
        if operator == "<=":
            return actual_tuple <= expected_tuple
        if operator == ">":
            return actual_tuple > expected_tuple
        if operator == "<":
            return actual_tuple < expected_tuple
        return actual_tuple == expected_tuple

    def _parse_version(self, version: str) -> Tuple[int, ...]:
        return tuple(int(part) for part in version.strip().split("."))

# 2019-01-29T11:24:49 update

# 2019-04-09T13:38:38 update

# 2019-04-11T11:24:12 update

# 2019-06-26T17:03:48 update

# 2019-07-03T14:55:48 update

# 2019-07-18T18:18:47 update

# 2019-11-05T11:27:19 update

# 2019-11-20T11:35:05 update

# 2019-11-23T15:28:54 update

# 2020-03-13T09:23:07 update

# 2020-03-30T19:31:18 update

# 2020-04-22T15:03:30 update

# 2020-07-21T10:00:48 update

# 2020-09-10T09:02:08 update

# 2020-09-10T13:39:12 update

# 2020-09-22T16:27:52 update

# 2020-10-15T10:33:14 update

# 2021-05-13T11:15:56 update

# 2021-07-07T14:57:13 update

# 2021-07-13T15:15:19 update

# 2021-07-27T10:18:16 update

# 2022-03-11T15:24:11 update

# 2022-09-22T13:24:20 update

# 2022-11-01T12:20:40 update

# 2023-01-30T12:32:27 update

# 2023-03-10T09:43:50 update

# 2023-05-10T14:28:01 update

# 2023-05-11T20:04:46 update

# 2023-05-30T17:00:59 update

# 2023-07-13T17:54:32 update

# 2023-07-20T19:04:20 update

# 2023-07-31T17:00:02 update

# 2023-09-05T19:42:07 update

# 2024-01-02T10:29:47 update

# 2024-09-17T12:45:29 update

# 2024-09-17T11:51:01 update

# 2024-11-06T18:20:15 update

# 2025-01-12T15:13:14 update

# 2025-01-14T20:24:39 update

# 2025-03-26T20:21:27 update

# 2025-04-10T18:27:06 update

# 2025-06-19T20:34:58 update

# 2025-06-21T20:23:53 update

# 2025-06-24T20:30:30 update

# 2025-07-03T13:28:03 update

# 2025-07-24T17:42:21 update

# 2025-08-19T17:42:23 update

# 2025-08-21T11:06:52 update

# 2025-10-24T09:10:08 update

# 2025-12-18T19:34:38 update

# 2026-02-06T11:22:22 update

# 2026-02-13T15:42:04 update

# 2026-04-10T08:16:30 update

# 2026-04-29T18:16:11 update
