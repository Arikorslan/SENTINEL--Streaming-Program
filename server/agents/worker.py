"""Reuse recording/detection, but source frames from a bounded latest-frame queue."""

import queue
import time

from numpy import ndarray

from ..engine import Worker, fit
from ..logging_setup import event
from ..settings import runtime


class AgentWorker(Worker):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        # Latest-frame handoff: holds at most one frame so a slow encoder drops old frames.
        self.frames: queue.Queue[tuple[ndarray, int]] = queue.Queue(maxsize=1)
        self.accepting = False
        self.last_input = 0.0
        self.frame_size: tuple[int, int, int] | None = None
        self.status = "waiting_for_agent"

    def submit(self, frame: ndarray, fps: int) -> None:
        with self.lock:
            self.accepting = True
            self.last_input = time.monotonic()
        try:
            self.frames.put_nowait((frame, fps))
        except queue.Full:
            try:
                self.frames.get_nowait()
            except queue.Empty:
                pass
            try:
                self.frames.put_nowait((frame, fps))
            except queue.Full:
                pass

    def pause(self) -> None:
        with self.lock:
            self.accepting = False
            self.jpeg = None
            self.last_frame = float("-inf")
        try:
            while True:
                self.frames.get_nowait()
        except queue.Empty:
            pass
        self.set_status("waiting_for_agent")

    def preview_due(self, now: float) -> bool:
        # Agents already push at a server-limited rate; network jitter bunches frames, so a
        # second rate cap would drop good frames. Publish every frame while someone watches.
        return self.viewed() or super().preview_due(now)

    def run(self) -> None:
        previous: ndarray | None = None
        try:
            while not self.halt.is_set():
                try:
                    frame, fps = self.frames.get(timeout=0.5)
                except queue.Empty:
                    if not self.accepting or time.monotonic() - self.last_input > 10:
                        self.pause()
                        self.finish_segment()
                        previous = None
                    continue
                if not self.accepting:
                    continue
                try:
                    previous = self.handle(frame, fps, previous)
                except Exception as exc:  # noqa: BLE001 - worker thread boundary; keep running
                    if self.status != "frame_error":
                        event("agent_frame_error", camera_id=self.id, error_type=type(exc).__name__)
                    self.set_status("frame_error")
        finally:
            self.pause()
            self.finish_segment()
            self.set_status("stopped")

    def handle(self, frame: ndarray, fps: int, previous: ndarray | None) -> ndarray | None:
        """Process one pushed frame: every frame is analyzed/recorded at the agent's rate."""
        if self.config["fps"] != fps:
            self.finish_segment()
            self.config["fps"] = fps
        frame = fit(frame, runtime("preview_width"), runtime("preview_height"))
        if self.frame_size != frame.shape[:2]:
            self.finish_segment()
            self.frame_size = frame.shape[:2]
            previous = None
        previous = self.process(frame, previous)
        if self.preview_due(time.monotonic()):
            with self.lock:
                accepting = self.accepting and not self.halt.is_set()
            if accepting and self.publish(frame):
                self.set_status("online")
        return previous
