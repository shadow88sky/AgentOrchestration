"""Asynchronous audit event delivery helpers."""

import asyncio
import inspect
import time
import uuid
from copy import deepcopy
from typing import Any, Awaitable, Callable, Dict, List, Optional


AuditPublisher = Callable[[Dict[str, Any]], Optional[Awaitable[None]]]


class AuditQueue:
    """Queue audit events while preserving request correlation metadata."""

    def __init__(self, publisher: AuditPublisher, max_retries: int = 3):
        self.publisher = publisher
        self.max_retries = max(0, max_retries)
        self._queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()
        self._dead_letters: List[Dict[str, Any]] = []

    async def enqueue(self, event: Dict[str, Any], request_id: Optional[str] = None) -> str:
        audit_event = self._prepare_event(event, request_id=request_id)
        await self._queue.put(audit_event)
        return audit_event["request_id"]

    async def publish_next(self) -> bool:
        if self._queue.empty():
            return False

        event = await self._queue.get()
        try:
            result = self.publisher(deepcopy(event))
            if inspect.isawaitable(result):
                await result
            return True
        except Exception as exc:
            await self._retry_or_dead_letter(event, exc)
            return False
        finally:
            self._queue.task_done()

    async def publish_batch(self, batch_size: int = 100) -> int:
        published = 0
        limit = min(max(0, batch_size), self.pending_count())
        for _ in range(limit):
            if self._queue.empty():
                break
            if await self.publish_next():
                published += 1
        return published

    def dead_letters(self) -> List[Dict[str, Any]]:
        return deepcopy(self._dead_letters)

    def pending_count(self) -> int:
        return self._queue.qsize()

    def _prepare_event(self, event: Dict[str, Any], request_id: Optional[str] = None) -> Dict[str, Any]:
        audit_event = deepcopy(event)
        correlation_id = request_id or audit_event.get("request_id") or self._new_request_id()
        audit_event["request_id"] = correlation_id
        audit_event.setdefault("metadata", {})
        audit_event["metadata"].setdefault("enqueued_at", time.time())
        audit_event["metadata"].setdefault("attempts", 0)
        return audit_event

    async def _retry_or_dead_letter(self, event: Dict[str, Any], exc: Exception) -> None:
        event["metadata"]["attempts"] += 1
        event["metadata"]["last_error"] = str(exc)
        if event["metadata"]["attempts"] > self.max_retries:
            self._dead_letters.append(deepcopy(event))
            return
        await self._queue.put(event)

    def _new_request_id(self) -> str:
        return f"req_{uuid.uuid4().hex}"
