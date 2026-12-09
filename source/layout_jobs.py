"""Run cancellable layout work and deliver results on the Qt UI thread."""
from contextlib import suppress
from logging import getLogger
from threading import Event

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal, Slot


class LayoutSignals(QObject):
    result = Signal(object, object)
    finished = Signal(object)


class LayoutJob(QRunnable):
    def __init__(self, work, apply):
        super().__init__()
        self.setAutoDelete(False)
        self.work = work
        self.apply = apply
        self.cancelled = Event()
        self.signals = LayoutSignals()

    def run(self):
        def publish(value):
            if not self.cancelled.is_set():
                with suppress(RuntimeError):
                    self.signals.result.emit(self, value)

        try:
            if not self.cancelled.is_set():
                self.work(self.cancelled.is_set, publish)
        except InterruptedError:
            pass
        except Exception:
            getLogger(__name__).exception('Could not complete document layout')
        finally:
            with suppress(RuntimeError):
                self.signals.finished.emit(self)


class LayoutQueue(QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.active = None
        self.pending = None

    def cancel(self, *_):
        if self.active is not None:
            self.active.cancelled.set()
        self.pending = None

    def submit(self, work, apply):
        self.cancel()
        self.pending = (work, apply)
        self.start_next()

    def start_next(self):
        if self.active is not None or self.pending is None:
            return
        self.active = job = LayoutJob(*self.pending)
        self.pending = None
        job.signals.result.connect(self.apply, Qt.QueuedConnection)
        job.signals.finished.connect(self.finished, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    @Slot(object, object)
    def apply(self, job, value):
        if job is self.active and not job.cancelled.is_set():
            job.apply(value)

    @Slot(object)
    def finished(self, job):
        if job is self.active:
            self.active = None
            self.start_next()
