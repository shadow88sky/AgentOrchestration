"""Task Scheduler — Priority-based task queuing and dispatch."""

import asyncio
from enum import Enum
import heapq
import time
from collections import defaultdict
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4


class PriorityClass(str, Enum):
    URGENT = "urgent"
    NORMAL = "normal"
    BACKGROUND = "background"


class PriorityQueue:
    def __init__(self):
        self._queue = []
        self._counter = 0

    def push(self, item: Any, priority: int = 0) -> None:
        heapq.heappush(self._queue, (-priority, self._counter, item))
        self._counter += 1

    def pop(self) -> Optional[Any]:
        if self._queue:
            return heapq.heappop(self._queue)[2]
        return None

    def pop_ready(self, blocked_classes: set) -> Optional[Any]:
        skipped = []
        selected = None
        while self._queue:
            entry = heapq.heappop(self._queue)
            task = entry[2]
            if task.get("priority_class") not in blocked_classes:
                selected = task
                break
            skipped.append(entry)
        for entry in skipped:
            heapq.heappush(self._queue, entry)
        return selected

    def priority_classes(self) -> set:
        return {entry[2].get("priority_class") for entry in self._queue}

    def peek(self) -> Optional[Any]:
        if self._queue:
            return self._queue[0][2]
        return None

    def __len__(self) -> int:
        return len(self._queue)


class TaskScheduler:
    def __init__(self, fairness_budgets: Optional[Dict[Union[PriorityClass, str], int]] = None):
        self._queues: Dict[str, PriorityQueue] = {}
        self._scheduled: Dict[str, Dict] = {}
        self._in_flight: Dict[str, Dict] = {}
        self._in_flight_by_class: Dict[str, int] = defaultdict(int)
        self._fairness_budgets = self._normalize_budgets(fairness_budgets)
        self._audit: List[Dict] = []
        self._max_retries = 3

    def enqueue(
        self,
        task: Dict,
        queue: str = "default",
        priority: int = 0,
        priority_class: Union[PriorityClass, str] = PriorityClass.NORMAL,
        preserve_id: bool = False,
    ) -> str:
        task_id = task.get("id") if preserve_id and task.get("id") else str(uuid4())
        task["id"] = task_id
        task["enqueued_at"] = time.time()
        task.setdefault("retries", 0)
        task["priority"] = priority
        task["priority_class"] = self._priority_class_name(priority_class)

        if queue not in self._queues:
            self._queues[queue] = PriorityQueue()
        self._queues[queue].push(task, priority)
        return task_id

    def schedule(
        self,
        task: Dict,
        delay: float,
        queue: str = "default",
        priority: int = 0,
        priority_class: Union[PriorityClass, str] = PriorityClass.NORMAL,
    ) -> str:
        task_id = str(uuid4())
        task["id"] = task_id
        task["retries"] = 0
        task["priority"] = priority
        task["priority_class"] = self._priority_class_name(priority_class)
        self._scheduled[task_id] = {
            "task": task,
            "due_at": time.time() + delay,
            "queue": queue,
            "priority": priority,
            "priority_class": task["priority_class"],
        }
        return task_id

    async def dequeue(self, queue: str = "default", timeout: float = 1.0) -> Optional[Dict]:
        now = time.time()
        expired = [tid for tid, item in self._scheduled.items() if item["due_at"] <= now]
        for tid in expired:
            scheduled = self._scheduled.pop(tid)
            self.enqueue(
                scheduled["task"],
                scheduled["queue"],
                scheduled["priority"],
                scheduled["priority_class"],
                preserve_id=True,
            )

        if queue in self._queues and len(self._queues[queue]) > 0:
            blocked_classes = self._blocked_priority_classes(queue)
            task = self._queues[queue].pop_ready(blocked_classes)
            if task:
                self._in_flight[task["id"]] = task
                self._in_flight_by_class[task["priority_class"]] += 1
                return task
        return None

    def complete(self, task_id: str) -> bool:
        task = self._in_flight.pop(task_id, None)
        if task is None:
            return False
        self._release_priority_class(task)
        return True

    def fail(self, task_id: str, queue: str = "default") -> bool:
        task = self._in_flight.pop(task_id, None)
        if task:
            self._release_priority_class(task)
            task["retries"] += 1
            if task["retries"] < self._max_retries:
                self.enqueue(
                    task,
                    queue,
                    priority=task.get("priority", 0),
                    priority_class=task.get("priority_class", PriorityClass.NORMAL),
                    preserve_id=True,
                )
                return True
        return False

    def fairness_stats(self) -> Dict[str, Dict]:
        return {
            priority_class.value: {
                "budget": self._fairness_budgets[priority_class.value],
                "in_flight": self._in_flight_by_class.get(priority_class.value, 0),
            }
            for priority_class in PriorityClass
        }

    def audit_records(self) -> List[Dict]:
        return list(self._audit)

    def _blocked_priority_classes(self, queue: str) -> set:
        queued_classes = self._queues[queue].priority_classes()
        blocked = set()
        for priority_class, budget in self._fairness_budgets.items():
            in_flight = self._in_flight_by_class.get(priority_class, 0)
            if priority_class in queued_classes and in_flight >= budget:
                blocked.add(priority_class)
                self._audit.append(
                    {
                        "event": "fairness_budget_deferred",
                        "queue": queue,
                        "priority_class": priority_class,
                        "budget": budget,
                        "in_flight": in_flight,
                    }
                )
        return blocked

    def _release_priority_class(self, task: Dict) -> None:
        priority_class = task.get("priority_class", PriorityClass.NORMAL.value)
        if self._in_flight_by_class.get(priority_class, 0) > 0:
            self._in_flight_by_class[priority_class] -= 1

    def _normalize_budgets(
        self,
        budgets: Optional[Dict[Union[PriorityClass, str], int]],
    ) -> Dict[str, int]:
        defaults = {
            PriorityClass.URGENT.value: 20,
            PriorityClass.NORMAL.value: 10,
            PriorityClass.BACKGROUND.value: 5,
        }
        for priority_class, budget in (budgets or {}).items():
            defaults[self._priority_class_name(priority_class)] = max(1, int(budget))
        return defaults

    def _priority_class_name(self, priority_class: Union[PriorityClass, str]) -> str:
        if isinstance(priority_class, PriorityClass):
            return priority_class.value
        return PriorityClass(priority_class).value

# 2019-04-25T08:37:12 update

# 2019-06-04T16:40:00 update

# 2019-07-11T12:01:28 update

# 2019-08-02T12:20:21 update

# 2019-08-23T10:38:50 update

# 2019-10-31T13:55:52 update

# 2019-11-04T20:12:32 update

# 2019-12-13T12:22:36 update

# 2020-02-01T10:32:37 update

# 2020-02-26T09:44:38 update

# 2020-03-09T19:00:55 update

# 2020-05-01T18:40:34 update

# 2020-05-12T15:10:31 update

# 2020-06-30T13:24:19 update

# 2020-09-22T16:00:45 update

# 2020-10-20T10:52:48 update

# 2020-10-21T12:18:08 update

# 2020-11-06T12:35:01 update

# 2020-12-09T08:09:33 update

# 2021-01-07T08:20:36 update

# 2021-10-02T15:23:16 update

# 2021-10-06T16:14:57 update

# 2021-10-06T09:27:41 update

# 2021-11-19T08:37:40 update

# 2022-03-01T16:39:54 update

# 2022-05-26T13:43:07 update

# 2022-06-02T10:50:58 update

# 2022-06-14T10:46:48 update

# 2022-07-31T16:44:34 update

# 2022-08-30T18:20:12 update

# 2022-11-04T14:47:03 update

# 2022-12-06T10:36:49 update

# 2022-12-22T13:21:12 update

# 2022-12-26T12:24:50 update

# 2023-03-09T08:09:55 update

# 2023-05-01T10:07:37 update

# 2023-06-08T14:32:15 update

# 2023-07-14T17:24:18 update

# 2023-12-14T08:38:31 update

# 2024-02-20T13:43:58 update

# 2024-03-24T08:52:42 update

# 2024-03-28T15:27:17 update

# 2024-03-29T18:10:33 update

# 2024-04-15T20:18:31 update

# 2024-05-27T13:11:52 update

# 2024-05-27T16:42:56 update

# 2024-06-20T13:03:45 update

# 2024-06-28T12:32:58 update

# 2024-07-10T14:10:16 update

# 2024-07-26T14:18:59 update

# 2024-08-12T08:21:05 update

# 2024-08-21T16:58:40 update

# 2024-09-27T19:54:30 update

# 2024-10-21T13:47:42 update

# 2024-11-11T09:19:27 update

# 2024-12-24T08:23:41 update

# 2025-02-14T10:35:15 update

# 2025-03-31T18:09:40 update

# 2025-06-21T17:32:49 update

# 2025-07-21T16:52:28 update

# 2025-08-20T19:45:16 update

# 2025-11-04T18:54:24 update

# 2025-12-09T20:17:36 update

# 2026-01-12T15:42:32 update

# 2026-01-23T14:41:20 update

# 2026-03-18T14:43:07 update

# 2026-04-13T11:43:19 update
