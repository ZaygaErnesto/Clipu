"""
In-process background task manager for long-running render jobs.
Runs blocking (CPU/IO bound) work in a thread executor and exposes a small
mutable state object that the SSE endpoint can poll.
"""
import asyncio
import inspect
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from clipu.errors import JobCancelled


@dataclass
class Task:
    id: str
    status: str = "queued"          # queued | running | done | error | cancelled
    stage: str = "queued"            # metadata|heatmap|peaks|transcript|downloading|rendering|done
    percent: float = 0.0
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "stage": self.stage,
            "percent": round(self.percent, 1),
            "result": self.result,
            "error": self.error,
        }


class TaskManager:
    # Finished tasks are kept briefly so the UI can still read their final
    # state, then dropped to bound memory usage in long-running sessions.
    TASK_TTL = 6 * 3600
    MAX_TASKS = 200

    def __init__(self) -> None:
        self.tasks: Dict[str, Task] = {}

    def _cleanup(self) -> None:
        cutoff = time.time() - self.TASK_TTL
        stale = [
            tid for tid, t in self.tasks.items()
            if t.status in ("done", "error", "cancelled") and t.created < cutoff
        ]
        for tid in stale:
            self.tasks.pop(tid, None)
        if len(self.tasks) > self.MAX_TASKS:
            # Drop only finished work. A running job is still streamed by SSE,
            # so evicting it would turn the stream into "unknown task_id".
            finished = sorted(
                (t for t in self.tasks.values() if t.status in ("done", "error", "cancelled")),
                key=lambda t: t.created,
            )
            for task in finished[: len(self.tasks) - self.MAX_TASKS]:
                self.tasks.pop(task.id, None)

    def create(self) -> Task:
        self._cleanup()
        task = Task(id=uuid.uuid4().hex[:12])
        self.tasks[task.id] = task
        return task

    def get(self, task_id: str) -> Optional[Task]:
        return self.tasks.get(task_id)

    def update(self, task_id: str, stage: str, percent: float) -> None:
        task = self.tasks.get(task_id)
        if task is None or task.status in ("done", "error", "cancelled"):
            return
        task.status = "running" if percent < 100 else task.status
        task.stage = stage
        task.percent = percent

    def update_result(self, task_id: str, result: Dict[str, Any]) -> None:
        task = self.tasks.get(task_id)
        if task is None or task.status in ("done", "error", "cancelled"):
            return
        task.result = result

    def cancel(self, task_id: str) -> Optional[Task]:
        """Ask a queued/running task to stop. Returns the task, or None."""
        task = self.tasks.get(task_id)
        if task is None:
            return None
        if task.status in ("done", "error", "cancelled"):
            return task
        task.cancel_event.set()
        task.status = "cancelled"
        task.stage = "cancelled"
        task.percent = 0.0
        return task

    def finish(self, task_id: str, result: Dict[str, Any]) -> None:
        task = self.tasks.get(task_id)
        if task is None or task.status == "cancelled":
            return
        task.status = "done"
        task.stage = "done"
        task.percent = 100.0
        task.result = result

    def fail(self, task_id: str, error: str) -> None:
        task = self.tasks.get(task_id)
        if task is None or task.status == "cancelled":
            return
        task.status = "error"
        task.error = error

    async def run(
        self,
        fn: Callable[..., Any],
        *args: Any,
        task_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Task:
        """Run ``fn`` in a thread executor, forwarding progress to the task state."""
        task = self.tasks[task_id] if task_id and task_id in self.tasks else self.create()
        if task.cancel_event.is_set():
            return task
        loop = asyncio.get_event_loop()
        task.status = "running"

        # Jobs that support co-operative cancellation opt in by declaring a
        # ``cancel_event`` parameter; call sites stay unchanged.
        try:
            accepts_cancel = "cancel_event" in inspect.signature(fn).parameters
        except (TypeError, ValueError):
            accepts_cancel = False
        if accepts_cancel:
            kwargs.setdefault("cancel_event", task.cancel_event)

        def progress_cb(stage: str, percent: float) -> None:
            self.update(task.id, stage, percent)

        def work() -> Any:
            return fn(*args, on_progress=progress_cb, **kwargs)

        try:
            result = await loop.run_in_executor(None, work)
            self.finish(task.id, result)
        except JobCancelled:
            self.cancel(task.id)
        except Exception as exc:  # noqa: BLE001 - surface any render failure to the UI
            self.fail(task.id, f"{type(exc).__name__}: {exc}")
        return task
