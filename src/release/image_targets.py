"""Validation for container image release targets."""

import re
from dataclasses import dataclass
from typing import Iterable, Set


TAG_PATTERN = re.compile(r"^v\d+\.\d+\.\d+(?:[-+][A-Za-z0-9_.-]+)?$")


class ReleaseImageTargetError(ValueError):
    """Raised when a release image target is not approved for publishing."""


@dataclass(frozen=True)
class ReleaseImageTarget:
    registry: str
    namespace: str
    image: str
    tag: str

    def summary(self) -> str:
        target = f"{self.registry}/{self.namespace}/{self.image}:{self.tag}"
        return f"approved release image target: {target}"


def parse_allowed_namespaces(value: str) -> Set[str]:
    namespaces = {
        item.strip().rstrip("/")
        for item in value.split(",")
        if item.strip()
    }
    if not namespaces:
        raise ReleaseImageTargetError("at least one allowed registry namespace is required")
    for namespace in namespaces:
        parts = namespace.split("/")
        if len(parts) < 2 or not parts[0] or any(not part for part in parts[1:]):
            raise ReleaseImageTargetError(
                "allowed namespaces must include registry host and namespace"
            )
    return namespaces


def validate_release_image_target(
    image_ref: str,
    allowed_namespaces: Iterable[str],
) -> ReleaseImageTarget:
    registry, path, tag = _parse_image_ref(image_ref)
    if not TAG_PATTERN.match(tag):
        raise ReleaseImageTargetError(
            "tag must be an immutable semantic release tag like v1.2.3"
        )

    allowed = set(allowed_namespaces)
    namespace = _match_allowed_namespace(registry, path, allowed)
    if namespace is None:
        allowed_registries = {item.split("/", 1)[0] for item in allowed}
        if registry not in allowed_registries:
            raise ReleaseImageTargetError(f"registry is not approved: {registry}")
        raise ReleaseImageTargetError(
            f"namespace is not approved for registry {registry}: {path}"
        )

    image = path[len(namespace) + 1:]
    if not image or "/" in image:
        raise ReleaseImageTargetError("image path must be exactly one name below namespace")

    return ReleaseImageTarget(
        registry=registry,
        namespace=namespace,
        image=image,
        tag=tag,
    )


def _parse_image_ref(image_ref: str) -> tuple[str, str, str]:
    if ":" not in image_ref:
        raise ReleaseImageTargetError("image tag is required")
    repository, tag = image_ref.rsplit(":", 1)
    if not tag:
        raise ReleaseImageTargetError("image tag is required")
    parts = repository.split("/")
    if len(parts) < 3:
        raise ReleaseImageTargetError(
            "image reference must include registry host, namespace, and image"
        )
    registry = parts[0]
    path = "/".join(parts[1:])
    if not registry or any(not part for part in parts[1:]):
        raise ReleaseImageTargetError("image reference contains an empty path segment")
    return registry, path, tag


def _match_allowed_namespace(
    registry: str,
    path: str,
    allowed_namespaces: Set[str],
) -> str | None:
    matches = []
    for allowed in allowed_namespaces:
        allowed_registry, allowed_namespace = allowed.split("/", 1)
        if registry != allowed_registry:
            continue
        if path == allowed_namespace or path.startswith(f"{allowed_namespace}/"):
            matches.append(allowed_namespace)
    if not matches:
        return None
    return max(matches, key=len)
