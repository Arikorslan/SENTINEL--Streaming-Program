"""Helpers shared by backend API tests."""

H = {"X-Sentinel-Client": "1"}  # header every state-changing browser/API request must send
PASSWORD = "correct-long-password"


def login(c, name="root"):
    """Sign in one of the seeded users (root/admin, watch/viewer, operate/operator)."""
    r = c.post("/api/login", headers=H, json={"username": name, "password": PASSWORD})
    assert r.status_code == 200
    return r.json()["token"]
