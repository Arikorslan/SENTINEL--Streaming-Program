import os
import tempfile

_tmp = tempfile.TemporaryDirectory(prefix="sentinel-tests-")
os.environ["SENTINEL_DATA"] = _tmp.name
os.environ["SENTINEL_COOKIE_SECURE"] = "0"
os.environ["SENTINEL_ORIGINS"] = "http://testserver"
