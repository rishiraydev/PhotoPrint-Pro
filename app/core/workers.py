"""Background QRunnable workers for non-blocking image processing, export, and printing."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, Signal


class WorkerSignals(QObject):
    """Signals emitted by background QRunnable tasks."""

    progress = Signal(int, int, str)  # current, total, message
    finished = Signal(object)         # result payload
    error = Signal(str)               # error message


class BackgroundTask(QRunnable):
    """Generic cancellable background task executed on QThreadPool."""

    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()
        self._cancelled = False
        self.setAutoDelete(True)

    def cancel(self) -> None:
        self._cancelled = True

    def is_cancelled(self) -> bool:
        return self._cancelled

    def run(self) -> None:
        try:
            result = self.fn(
                *self.args,
                progress_cb=self._emit_progress,
                cancel_check=self.is_cancelled,
                **self.kwargs,
            )
            if not self._cancelled:
                self.signals.finished.emit(result)
        except InterruptedError:
            self.signals.error.emit("Cancelled by user.")
        except MemoryError:
            self.signals.error.emit(
                "Insufficient memory for this resolution. Try 300/600 PPI or fewer pages."
            )
        except Exception as exc:
            self.signals.error.emit(str(exc))

    def _emit_progress(self, cur: int, total: int, msg: str = "") -> None:
        if not self._cancelled:
            self.signals.progress.emit(cur, total, msg)
