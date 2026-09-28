"""Recording preflight diagnostics without exposing camera URLs or native stderr."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from . import config, settings


def ffmpeg_executable():
    configured=settings.active_restart['ffmpeg_path']
    if configured:
        return configured if Path(configured).is_file() else None
    return shutil.which('ffmpeg')


def diagnostics(engine):
    path=ffmpeg_executable()
    encoder=False
    problem='FFmpeg not found. Install FFmpeg with libx264, reopen the terminal and restart the backend, or set its absolute path in Settings and restart.'
    if path:
        try:
            result=subprocess.run([path,'-nostdin','-hide_banner','-encoders'],capture_output=True,timeout=15)
            encoder=result.returncode==0 and b'libx264' in result.stdout
            problem='' if encoder else 'FFmpeg does not advertise libx264; install a build with H.264 encoding support.'
        except (OSError,subprocess.TimeoutExpired):
            problem='FFmpeg could not run or timed out. Check the executable path and permissions on the backend.'
    writable=False
    try:
        with tempfile.TemporaryFile(dir=config.MEDIA) as f:
            f.write(b'sentinel-storage-check');f.flush();os.fsync(f.fileno())
        writable=True
    except OSError:pass
    try:free=shutil.disk_usage(config.MEDIA).free
    except OSError:free=0
    cameras=[]
    from .store import db
    from .engine import load_config
    with db() as c:rows=c.execute('SELECT * FROM cameras ORDER BY name').fetchall()
    for row in rows:
        camera=load_config(row);worker=engine.workers.get(row['id'])
        status=worker.recording_status if worker else 'stopped'
        if not camera['recording']:hint='Recording is disabled for this camera. Enable Record on its camera tile.'
        elif not worker or worker.status!='online':hint='No live frames are arriving; fix the stream connection/authentication first.'
        elif status=='recording':hint=f"Segment in progress. Wait up to {settings.runtime('segment_seconds')} seconds plus encoding time, then Refresh."
        else:hint={'ffmpeg_missing':problem,'disk_low':'Free storage is below the configured reserve.','writer_error':'OpenCV could not open a temporary MJPEG writer. Check storage permissions and OpenCV support.','encoder_error':'Segment encoding failed. Check FFmpeg/libx264, available space and timeout.','storage_error':'Storage write/cleanup failed. Check permissions and disk availability.','finalizing':'Encoding MP4; the segment appears only when this finishes.'}.get(status,'Check the recording status and storage/encoder diagnostics.')
        cameras.append({'id':row['id'],'name':row['name'],'enabled':camera['recording'],'stream_status':worker.status if worker else 'stopped','recording_status':status,'hint':hint})
    return {'ffmpeg_path':path or '', 'libx264':encoder,'encoder_message':problem or 'FFmpeg with libx264 is available.',
            'media_directory':str(config.MEDIA),'storage_writable':writable,'free_mb':round(free/1024**2,1),
            'minimum_free_mb':settings.runtime('min_free_mb'),'segment_seconds':settings.runtime('segment_seconds'),
            'ready':encoder and writable and free>=settings.runtime('min_free_mb')*1024**2,'cameras':cameras,
            'ai_ready':engine.detector is not None,'ai_message':getattr(engine,'ai_error',''),
            'note':'Preflight is not a camera recording test. Live frames must arrive. MP4 files appear only after finalization. Recordings are reduced-resolution, silent segments.'}


def self_test():
    import cv2
    import numpy as np
    path=ffmpeg_executable()
    if not path:return {'ok':False,'message':'FFmpeg is missing. Configure its path and restart the backend.'}
    try:
        with tempfile.TemporaryDirectory(prefix='recording-check-',dir=config.MEDIA) as directory:
            raw=Path(directory)/'check.avi';output=Path(directory)/'check.mp4'
            writer=cv2.VideoWriter(str(raw),cv2.VideoWriter_fourcc(*'MJPG'),4,(320,180))
            try:
                if not writer.isOpened():return {'ok':False,'message':'OpenCV MJPEG writer could not open. Check permissions and installed OpenCV build.'}
                for i in range(12):
                    frame=np.zeros((180,320,3),np.uint8);frame[:,i*20:i*20+20]=(40,180,80);writer.write(frame)
            finally:writer.release()
            result=subprocess.run([path,'-nostdin','-hide_banner','-loglevel','error','-y','-i',str(raw),'-an','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p','-movflags','+faststart',str(output)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
            if result.returncode or not output.is_file():return {'ok':False,'message':'FFmpeg H.264 encoding failed. Check encoder support, permissions, and free space.'}
            cap=cv2.VideoCapture(str(output))
            try:ok,frame=cap.read()
            finally:cap.release()
            return {'ok':bool(ok),'message':'Synthetic write → H.264 encode → decode test passed. This does not test the camera connection; no test clip was added to your library.' if ok else 'Encoded file could not be decoded.'}
    except (OSError,subprocess.TimeoutExpired,cv2.error):
        return {'ok':False,'message':'Recording self-test failed. Check FFmpeg, storage permissions/free space and OpenCV installation.'}
