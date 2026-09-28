"""Single-process runtime objects shared by HTTP adapters and lifecycle hooks."""

import threading
import secrets
from collections import OrderedDict
from .engine import Engine
from . import security

engine = Engine()
mutation_lock = threading.Lock()
ptz_lock = threading.Lock()
login_lock = threading.Lock()
recording_test_lock = threading.Lock()
attempts = OrderedDict()
dummy_hash = security.hasher.hash(secrets.token_urlsafe(24))
