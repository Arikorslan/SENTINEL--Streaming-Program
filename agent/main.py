"""Visible, owner-installed webcam agent. No audio, screen capture or remote commands."""

import argparse
import logging
import multiprocessing
import os
import signal
import sys
import threading
import time
from collections.abc import Callable, Sequence
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .capture import CaptureSupervisor
from .config import AgentConfig, load_config, read_token
from .transport import AuthorizationLost, DeliveryError, Transport

log = logging.getLogger("sentinel.agent")


def configure_logging(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    log.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for handler in (
        logging.StreamHandler(),
        RotatingFileHandler(path, maxBytes=1024 * 1024, backupCount=3, encoding="utf-8"),
    ):
        handler.setFormatter(formatter)
        log.addHandler(handler)
    path.chmod(0o600)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def run(
    config: AgentConfig,
    token: str,
    stop: threading.Event | None = None,
    transport_factory: Callable[[AgentConfig, str], Transport] = Transport,
    capture_factory: Callable[[AgentConfig], CaptureSupervisor] = CaptureSupervisor,
) -> int:
    stop = stop or threading.Event()
    transport = transport_factory(config, token)
    capture: CaptureSupervisor | None = None  # created only after the backend accepts the token
    heartbeat_due = 0.0
    retry_due = 0.0
    last_status = None
    authenticated = False
    log.warning(
        "Webcam capture is %s. This process sends the first available configured webcam to the"
        " authorized Sentinel backend. Stop the process/task/service or set enabled=false to"
        " disable capture.",
        "ENABLED" if config.enabled else "DISABLED",
    )
    try:
        while not stop.is_set():
            now = time.monotonic()
            if now < retry_due:
                stop.wait(min(0.2, retry_due - now))
                continue
            try:
                # Do not open a webcam until the device credential is accepted.
                if not authenticated:
                    transport.heartbeat("searching" if config.enabled else "disabled", None)
                    authenticated = True
                    capture = capture_factory(config)
                    heartbeat_due = 0
                if capture is None:  # unreachable: set when authenticated becomes True
                    continue
                data = capture.poll()
                status = capture.status
                if status != last_status:
                    log.info("Capture status: %s; selected index: %s", status, capture.index)
                    last_status = status
                    heartbeat_due = 0
                if now >= heartbeat_due:
                    transport.heartbeat(status, capture.index)
                    heartbeat_due = now + config.heartbeat_seconds
                if data is not None:
                    transport.frame(data)
            except DeliveryError as exc:
                log.warning("%s", exc)
                # Release the webcam during a network outage instead of capturing unseen data
                # indefinitely.
                if capture is not None:
                    capture.close()
                    capture = None
                authenticated = False
                last_status = None
                retry_due = time.monotonic() + config.reconnect_seconds
            stop.wait(0.02)
    except AuthorizationLost as exc:
        log.error("%s", exc)
        return 2
    finally:
        if capture is not None:
            capture.close()
        try:
            transport.heartbeat("stopping", None)
        except (AuthorizationLost, DeliveryError):
            pass
        transport.close()
        log.info("Agent stopped; webcam released")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="JSON or INI configuration path")
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Validate configuration/token without network or webcam access",
    )
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        token = read_token(config.token_file)
        if args.check_config:
            print("Configuration and token format valid. No webcam or network was opened.")
            return 0
        if os.name != "nt":
            os.umask(0o077)
        configure_logging(config.log_file)
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *args: stop.set())
        return run(config, token, stop)
    except (ValueError, OSError) as exc:
        # Parsing errors are deliberately generic: never dump the configuration or token.
        print(
            "Agent configuration/startup error ("
            + type(exc).__name__
            + "). Check file paths, schema, token permissions and HTTPS settings.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
