"""Single-process runtime objects shared by HTTP adapters and lifecycle hooks."""

import secrets
import threading
from collections import OrderedDict, deque

from . import security
from .engine import Engine

engine = Engine()
mutation_lock = threading.Lock()
ptz_lock = threading.Lock()
login_lock = threading.Lock()
recording_test_lock = threading.Lock()
attempts: OrderedDict[str, deque[float]] = OrderedDict()  # recent login times per client
dummy_hash = security.hasher.hash(secrets.token_urlsafe(24))
