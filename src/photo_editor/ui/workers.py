"""Small QRunnable wrapper for cancellable-by-generation image tasks."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class WorkerSignals(QObject):
    completed = Signal(int, object)
    failed = Signal(int, str)


class ImageTask(QRunnable):
    def __init__(self, token: int, function: Callable[[], object]) -> None:
        super().__init__()
        self.token = token
        self.function = function
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        try:
            result = self.function()
        except Exception as exc:  # Worker boundary: report to the UI thread.
            self.signals.failed.emit(self.token, str(exc))
            return
        self.signals.completed.emit(self.token, result)

