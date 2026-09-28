"""Bounded, best-effort decoded substream workers. Not a lossless NVR pipeline."""
import json
import logging
import os
import shutil
import subprocess
import threading
import time
import uuid
from urllib.parse import quote

# Must be set before opening VideoCapture. Do not log stream URLs.
os.environ.setdefault('OPENCV_FFMPEG_CAPTURE_OPTIONS', 'rtsp_transport;tcp')
os.environ.setdefault('OPENCV_IO_MAX_IMAGE_PIXELS', '4194304')
import cv2
from .config import MEDIA, QUOTA_GB, RETENTION_DAYS, AI_MODEL
from .security import decrypt
from .store import db
from .logging_setup import event
from .settings import runtime
from .recording_tools import ffmpeg_executable


def source(config):
    if config['kind'] == 'usb':
        return config['usb_index']
    auth = ''
    if config['username']:
        auth = quote(config['username'], safe='') + ':' + quote(config['password'], safe='') + '@'
    host = config['host']
    if ':' in host:
        host = '[' + host + ']'
    return f"rtsp://{auth}{host}:{config['port']}{config['path']}"


def load_config(row):
    return json.loads(decrypt(row['config']))


def add_event(camera_id, kind, details):
    event('camera_event', camera_id=camera_id, kind=kind)
    with db() as c:
        c.execute('INSERT INTO events(camera_id,kind,details,created) VALUES(?,?,?,?)',
                  (camera_id, kind, details, time.time()))


_prune_lock = threading.Lock()

def prune():
    with _prune_lock:
        _prune()

def _prune():
    cutoff = time.time() - RETENTION_DAYS * 86400
    with db() as c:
        rows = c.execute('SELECT * FROM recordings ORDER BY created').fetchall()
        total = sum(r['size'] for r in rows)
        for r in rows:
            if r['created'] >= cutoff and total <= QUOTA_GB * 1_000_000_000:
                break
            (MEDIA / r['filename']).unlink(missing_ok=True)
            c.execute('DELETE FROM recordings WHERE id=?', (r['id'],))
            total -= r['size']
        # Limit metadata growth; audit history is retained for 90 days.
        c.execute('DELETE FROM events WHERE created < ?', (time.time()-runtime('event_retention_days')*86400,))
        c.execute('DELETE FROM audit WHERE created < ?', (time.time()-90*86400,))


class Worker:
    def __init__(self, camera_id, config, detector=None, ai_lock=None):
        self.id, self.config = camera_id, config
        self.detector, self.ai_lock = detector, ai_lock
        self.halt = threading.Event()
        self.lock = threading.Lock()
        self.jpeg = None
        self.last_frame = 0
        self.status = 'connecting'
        self.recording_status = 'off'
        self.ai_status = 'ready' if detector else 'unavailable'
        self.writer = None
        self.raw = None
        self.started = 0
        self.last_event = 0
        self.last_ai = 0
        self.thread = threading.Thread(target=self.run, daemon=True, name='camera-'+camera_id)

    def set_status(self, status):
        if self.status != status:
            event('camera_status', camera_id=self.id, status=status)
        self.status = status

    def start(self):
        event('camera_worker_start', camera_id=self.id)
        self.thread.start()

    def snapshot(self):
        with self.lock:
            return self.jpeg if time.time()-self.last_frame < 10 else None

    def finish_segment(self):
        if self.writer is None:
            return
        self.writer.release()
        self.writer = None
        raw = self.raw
        output = raw.with_suffix('.mp4')
        try:
            self.recording_status = 'finalizing'
            result = subprocess.run([ffmpeg_executable() or 'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-y', '-i', str(raw), '-an', '-c:v', 'libx264', '-preset', 'ultrafast',
                '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(output)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=runtime('encoder_timeout'))
            if result.returncode or not output.exists() or output.stat().st_size == 0:
                raise RuntimeError('Encoder failed')
            with _prune_lock, db() as c:
                c.execute('INSERT INTO recordings VALUES(?,?,?,?,?)',
                    (output.stem, self.id, output.name, self.started, output.stat().st_size))
            prune()
            self.recording_status = 'ready'
            event('recording_finalized', camera_id=self.id, recording_id=output.stem, size=output.stat().st_size)
        except Exception:
            output.unlink(missing_ok=True)
            self.recording_status = 'encoder_error'
            add_event(self.id, 'recording_error', 'Segment could not be finalized; check FFmpeg and free disk space')
        finally:
            raw.unlink(missing_ok=True)

    def record(self, frame):
        if not self.config['recording']:
            return
        if not ffmpeg_executable():
            self.recording_status = 'ffmpeg_missing'
            return
        if self.writer is not None and time.time()-self.started >= runtime('segment_seconds'):
            self.finish_segment()
        if self.writer is None:
            prune()
            if shutil.disk_usage(MEDIA).free < runtime('min_free_mb')*1024*1024:
                self.recording_status = 'disk_low'
                return
            self.raw = MEDIA / (uuid.uuid4().hex + '.avi')
            self.started = time.time()
            self.writer = cv2.VideoWriter(str(self.raw), cv2.VideoWriter_fourcc(*'MJPG'),
                self.config['fps'], (frame.shape[1], frame.shape[0]))
            if not self.writer.isOpened():
                self.writer.release()
                self.writer = None
                self.raw.unlink(missing_ok=True)
                self.recording_status = 'writer_error'
                return
        self.writer.write(frame)
        self.recording_status = 'recording'

    def analyze(self, frame, previous):
        small = cv2.resize(frame, (320, 180))
        gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (7, 7), 0)
        now = time.time()
        if self.config['motion'] and previous is not None and now-self.last_event > runtime('motion_cooldown_seconds'):
            mask = cv2.threshold(cv2.absdiff(gray, previous), 25, 255, cv2.THRESH_BINARY)[1]
            ratio = cv2.countNonZero(mask) / mask.size
            if ratio > self.config['motion_threshold']:
                add_event(self.id, 'motion', f'Changed image area: {ratio:.1%}')
                self.last_event = now
        if self.config['ai'] and self.detector and now-self.last_ai >= runtime('ai_interval_seconds'):
            # Shared model avoids one model allocation per camera. Never block another worker.
            if self.ai_lock.acquire(blocking=False):
                try:
                    self.last_ai = now
                    result = self.detector.predict(frame, classes=[0, 2, 3, 5, 7], conf=runtime('ai_confidence'),
                        imgsz=320, verbose=False)[0]
                    labels = sorted({result.names[int(x)] for x in result.boxes.cls.tolist()})
                    if labels:
                        add_event(self.id, 'detection', ', '.join(labels))
                    self.ai_status = 'ready'
                except Exception:
                    self.ai_status = 'inference_error'
                finally:
                    self.ai_lock.release()
        return gray

    def run(self):
        cap = None
        try:
            while not self.halt.is_set():
                self.set_status('connecting')
                try:
                    if self.config['kind'] == 'ip':
                        cap = cv2.VideoCapture(source(self.config), cv2.CAP_FFMPEG, [
                            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, runtime('open_timeout_ms'),
                            cv2.CAP_PROP_READ_TIMEOUT_MSEC, runtime('read_timeout_ms')])
                    else:
                        cap = cv2.VideoCapture(source(self.config))
                    if not cap.isOpened():
                        raise RuntimeError('Unavailable')
                    previous = None
                    width, height = runtime("preview_width"), runtime("preview_height")
                    while not self.halt.is_set():
                        started = time.monotonic()
                        ok, frame = cap.read()
                        if not ok:
                            break
                        # Bound downstream processing and browser bandwidth.
                        h, w = frame.shape[:2]
                        scale = min(1., width / w, height / h)
                        frame = cv2.resize(frame, (max(2, int(w*scale)//2*2), max(2, int(h*scale)//2*2)))
                        previous = self.analyze(frame, previous)
                        try:
                            self.record(frame)
                        except Exception:
                            if self.writer is not None:
                                self.writer.release(); self.writer=None
                            if self.recording_status!='storage_error':
                                event('recording_storage_error',camera_id=self.id)
                            self.recording_status='storage_error' 
                        ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, runtime('jpeg_quality')])
                        if ok:
                            with self.lock:
                                self.jpeg = encoded.tobytes()
                                self.last_frame = time.time()
                        self.set_status('online')
                        self.halt.wait(max(0, 1/self.config['fps'] - (time.monotonic()-started)))
                except Exception:
                    self.set_status('error')
                finally:
                    if cap is not None:
                        cap.release()
                    self.finish_segment()
                if not self.halt.is_set():
                    self.set_status('offline')
                    self.halt.wait(runtime('reconnect_seconds'))
        finally:
            self.set_status('stopped')
            if cap is not None:
                cap.release()
            self.finish_segment()


class Engine:
    def __init__(self):
        self.workers = {}
        self.detector = None
        self.ai_lock = threading.Lock()
        self.maintenance_stop = threading.Event()
        self.maintenance = None

    def start(self):
        self.ai_error=''
        if AI_MODEL:
            try:
                from pathlib import Path
                if not Path(AI_MODEL).is_file():
                    raise RuntimeError('Trusted local model unavailable')
                from ultralytics import YOLO
                self.detector = YOLO(AI_MODEL)
            except Exception as exc:
                self.detector=None
                self.ai_error='AI model/dependencies unavailable; review the trusted local model setting and installed AI extra.'
                event('ai_start_failed',error_type=type(exc).__name__)
        with db() as c:
            rows = c.execute('SELECT * FROM cameras').fetchall()
        for row in rows:
            self.add(row['id'], load_config(row))
        self.maintenance_stop.clear()
        def maintain():
            while not self.maintenance_stop.wait(60):
                try:
                    prune()
                except Exception:
                    logging.getLogger(__name__).error('Retention cleanup failed; inspect storage permissions and free space')
        self.maintenance = threading.Thread(target=maintain, daemon=True)
        self.maintenance.start()

    def add(self, camera_id, config):
        from .agents.worker import AgentWorker
        factory = AgentWorker if config['kind']=='agent' else Worker
        worker = factory(camera_id, config, self.detector, self.ai_lock)
        self.workers[camera_id] = worker
        worker.start()

    def stop_one(self, camera_id):
        worker = self.workers.get(camera_id)
        if worker:
            worker.halt.set()
            worker.thread.join(timeout=runtime('encoder_timeout')+runtime('read_timeout_ms')/1000+runtime('open_timeout_ms')/1000+20)
            if worker.thread.is_alive():
                raise RuntimeError('Capture driver did not stop; restart server before retrying')
            self.workers.pop(camera_id, None)

    def stop(self):
        self.maintenance_stop.set()
        for worker in self.workers.values():
            worker.halt.set()
        for camera_id in list(self.workers):
            self.stop_one(camera_id)
        if self.maintenance:
            self.maintenance.join(timeout=5)
