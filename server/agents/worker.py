"""Reuse recording/detection, but source frames from a bounded latest-frame queue."""

import queue
import time
import cv2
from ..engine import Worker
from ..settings import runtime
from ..logging_setup import event


class AgentWorker(Worker):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.frames = queue.Queue(maxsize=1)
        self.accepting = False
        self.last_input = 0
        self.frame_size = None
        self.status = "waiting_for_agent"

    def submit(self, frame, fps):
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

    def pause(self):
        with self.lock:
            self.accepting = False
            self.jpeg = None
            self.last_frame = 0
        try:
            while True:
                self.frames.get_nowait()
        except queue.Empty:
            pass
        self.set_status("waiting_for_agent")

    def run(self):
        previous = None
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
                    if self.config["fps"] != fps:
                        self.finish_segment()
                        self.config["fps"] = fps
                    h, w = frame.shape[:2]
                    scale = min(
                        1.0, runtime("preview_width") / w, runtime("preview_height") / h
                    )
                    frame = cv2.resize(
                        frame,
                        (
                            max(2, int(w * scale) // 2 * 2),
                            max(2, int(h * scale) // 2 * 2),
                        ),
                    )
                    if self.frame_size != frame.shape[:2]:
                        self.finish_segment()
                        self.frame_size = frame.shape[:2]
                        previous = None
                    previous = self.analyze(frame, previous)
                    try:
                        self.record(frame)
                    except Exception:
                        self.recording_status = "storage_error"
                        event("agent_recording_storage_error", camera_id=self.id)
                    ok, data = cv2.imencode(
                        ".jpg",
                        frame,
                        [cv2.IMWRITE_JPEG_QUALITY, runtime("jpeg_quality")],
                    )
                    if ok:
                        with self.lock:
                            if self.accepting and not self.halt.is_set():
                                self.jpeg = data.tobytes()
                                self.last_frame = time.time()
                                self.status = "online"
                except Exception:
                    self.set_status("frame_error")
        finally:
            self.pause()
            self.finish_segment()
            self.set_status("stopped")
