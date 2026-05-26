"""Data lake ingestion governance."""

import uuid
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Set, Tuple


class PolicyViolation(Exception):
    """Raised when a data lake write violates governance policy."""


@dataclass(frozen=True)
class IngestionManifest:
    purpose: str
    data_class: str
    owner: str
    destination: str


class DataClassificationRegistry:
    def __init__(self):
        self._destinations: Dict[str, Dict[str, Set[str]]] = {}

    def approve_destination(
        self,
        destination: str,
        data_classes: Iterable[str],
        purposes: Iterable[str],
    ) -> None:
        self._destinations[destination] = {
            "data_classes": set(data_classes),
            "purposes": set(purposes),
        }

    def allows(self, destination: str, data_class: str, purpose: str) -> bool:
        policy = self._destinations.get(destination)
        if not policy:
            return False
        return data_class in policy["data_classes"] and purpose in policy["purposes"]


class DataLakeIngestionPipeline:
    def __init__(self, registry: DataClassificationRegistry):
        self._registry = registry
        self._records: List[Dict[str, Any]] = []
        self._audit_records: List[Dict[str, str]] = []

    def write(self, manifest: IngestionManifest, payload: Dict[str, Any]) -> str:
        self._validate_manifest(manifest)
        if not self._registry.allows(manifest.destination, manifest.data_class, manifest.purpose):
            raise PolicyViolation("destination_policy_denied")

        record_id = str(uuid.uuid4())
        self._records.append({
            "id": record_id,
            "manifest": manifest,
            "payload": dict(payload),
        })
        self._audit_records.append({
            "event": "data_lake_write",
            "purpose": manifest.purpose,
            "owner": manifest.owner,
            "destination": manifest.destination,
            "data_class": manifest.data_class,
        })
        return record_id

    def audit_records(self) -> List[Dict[str, str]]:
        return list(self._audit_records)

    def audit_report(self) -> List[Dict[str, Any]]:
        grouped = Counter(
            (
                record["purpose"],
                record["owner"],
                record["destination"],
                record["data_class"],
            )
            for record in self._audit_records
        )
        return [
            {
                "purpose": purpose,
                "owner": owner,
                "destination": destination,
                "data_class": data_class,
                "writes": writes,
            }
            for (purpose, owner, destination, data_class), writes in sorted(grouped.items())
        ]

    def _validate_manifest(self, manifest: IngestionManifest) -> None:
        required = {
            "purpose": manifest.purpose,
            "data_class": manifest.data_class,
            "owner": manifest.owner,
            "destination": manifest.destination,
        }
        for field, value in required.items():
            if not value:
                raise PolicyViolation(f"missing_{field}")
