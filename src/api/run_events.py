"""Run event pagination service."""

from typing import Dict, List


MAX_RUN_EVENT_WINDOW = 500


class InMemoryRunEventStore:
    def __init__(self):
        self._events: Dict[str, List[Dict]] = {}

    def add_event(self, run_id: str, event: Dict) -> None:
        self._events.setdefault(run_id, []).append(event)

    def list_events(
        self,
        run_id: str,
        tenant_id: str,
        offset: int,
        limit: int,
    ) -> List[Dict]:
        events = self._events.get(run_id, [])
        page = events[offset:offset + limit]
        return [event for event in page if event.get("tenant_id") == tenant_id]


class RunEventService:
    def __init__(self, event_store=None, max_window: int = MAX_RUN_EVENT_WINDOW):
        self.event_store = event_store or InMemoryRunEventStore()
        self.max_window = max_window

    def list_run_events(
        self,
        run_id: str,
        tenant_id: str,
        offset: int,
        limit: int,
    ) -> List[Dict]:
        if offset < 0 or limit <= 0:
            raise ValueError("Invalid pagination window")
        if limit > self.max_window:
            raise OverflowError("Pagination window too large")
        return self.event_store.list_events(run_id, tenant_id, offset, limit)
