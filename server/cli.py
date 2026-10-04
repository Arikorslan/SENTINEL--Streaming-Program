import argparse
import getpass

from .security import cipher, hasher
from .store import db, initialize


def main() -> None:
    p = argparse.ArgumentParser(description="Initialize Sentinel or create/reset a local user")
    p.add_argument("username")
    p.add_argument("--role", choices=["admin", "operator", "viewer"], default="admin")
    args = p.parse_args()
    password = getpass.getpass("New password (at least 12 characters): ")
    if len(password) < 12 or len(password) > 256:
        p.error("Password must be 12–256 characters")
    if password != getpass.getpass("Confirm password: "):
        p.error("Passwords do not match")
    initialize()
    cipher()
    with db() as c:
        c.execute(
            "INSERT INTO users(username,password,role) VALUES(?,?,?) ON CONFLICT(username) "
            "DO UPDATE SET password=excluded.password,role=excluded.role",
            (args.username, hasher.hash(password), args.role),
        )
        c.execute(
            "DELETE FROM sessions WHERE user_id=(SELECT id FROM users WHERE username=?)",
            (args.username,),
        )
    print("User saved; previous sessions revoked. Protect the data directory and encryption key.")


if __name__ == "__main__":
    main()
