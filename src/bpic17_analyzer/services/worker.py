"""Background QRunnable worker infrastructure for non-blocking XES, analysis, and export tasks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal


class WorkerSignals(QObject):
    """Qt signals emitted by a BackgroundWorker onto the main GUI thread."""

    started = Signal(str)
    finished = Signal(str, object)
    error = Signal(str, str)


class BackgroundWorker(QRunnable):
    """Generic QRunnable executing a pure-Python callable in QThreadPool."""

    def __init__(
        self,
        task_id: str,
        fn: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ) -> None:
        super().__init__()
        self.task_id = task_id
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        self.signals.started.emit(self.task_id)
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:
            self.signals.error.emit(self.task_id, str(exc))
            return
        self.signals.finished.emit(self.task_id, result)
