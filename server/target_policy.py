"""Exact destination approvals. No credentials or stream paths are stored here."""

import ipaddress
import re
import socket
from typing import Any

from .store import db

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
Address = ipaddress.IPv4Address | ipaddress.IPv6Address

PRIVATE = tuple(
    ipaddress.ip_network(value)
    for value in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7")
)
SHARED = ipaddress.ip_network("100.64.0.0/10")
METADATA = {
    ipaddress.ip_address(value) for value in ("100.100.100.200", "168.63.129.16", "fd00:ec2::254")
}


class ApprovalRequired(ValueError):
    def __init__(self, target: str, port: int) -> None:
        super().__init__(
            "Destination is not approved; confirm the exact host/IP and port in the approval prompt"
        )
        self.target, self.port = target, port

    def detail(self) -> dict[str, Any]:
        return {
            "code": "target_approval_required",
            "target": self.target,
            "port": self.port,
            "message": str(self),
        }


def normalize_target(value: str) -> str:
    value = value.strip().lower().rstrip(".")
    if not value or "%" in value:
        raise ValueError("Enter a valid camera IP address or hostname")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        try:
            value = value.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError("Invalid camera hostname") from None
        if len(value) > 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in value.split(".")
        ):
            raise ValueError(
                "Invalid camera hostname; do not enter a URL or network range here"
            ) from None
        if value == "localhost" or value.endswith(".localhost"):
            raise ValueError("Loopback destinations are not permitted") from None
        return value


def address_allowed_to_approve(address: Address, networks: list[Network]) -> bool:
    ip = getattr(address, "ipv4_mapped", None) or address
    if (
        ip in METADATA
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_unspecified
        or ip.is_reserved
    ):
        return False
    return (
        ip.is_global
        or any(ip in network for network in PRIVATE)
        or (ip in SHARED and any(ip in network for network in networks))
    )


def stored_approval(target: str, port: int) -> bool:
    with db() as c:
        # Pure model validation is also used before application initialization in tools/tests.
        if not c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='camera_target_approvals'"
        ).fetchone():
            return False
        return (
            c.execute(
                "SELECT 1 FROM camera_target_approvals WHERE target=? AND port=?", (target, port)
            ).fetchone()
            is not None
        )


def inspect_target(
    value: str, port: int, networks: list[Network], hosts: set[str]
) -> dict[str, Any]:
    target = normalize_target(value)
    try:
        address = ipaddress.ip_address(target)
    except ValueError:
        kind = "hostname"
        allowed = target in hosts or stored_approval(target, port)
    else:
        kind = "ip"
        if not address_allowed_to_approve(address, networks):
            raise ValueError("This camera IP is not permitted and cannot be approved")
        allowed = any(address in network for network in networks) or stored_approval(target, port)
    return {"target": target, "port": port, "kind": kind, "approval_required": not allowed}


def resolve_target(value: str, port: int, networks: list[Network]) -> list[Address]:
    target = normalize_target(value)
    try:
        address = ipaddress.ip_address(target)
    except ValueError:
        try:
            answers = {
                ipaddress.ip_address(row[4][0])
                for row in socket.getaddrinfo(target, port, type=socket.SOCK_STREAM)
            }
        except (OSError, ValueError):
            raise ValueError(
                "Camera hostname could not be resolved; check spelling and backend DNS connectivity"
            ) from None
        if not answers:
            raise ValueError("Camera hostname has no usable addresses") from None
        for ip in answers:
            # A DNS name is not permission to expand the private network allowlist.
            private_allowed = any(ip in net for net in networks) or stored_approval(str(ip), port)
            if not address_allowed_to_approve(ip, networks) or not (
                ip.is_global or private_allowed
            ):
                raise ValueError("Camera hostname resolved to a disallowed address") from None
        return sorted(answers, key=lambda ip: (ip.version, int(ip)))
    else:
        if not address_allowed_to_approve(address, networks):
            raise ValueError("This camera IP is not permitted and cannot be approved")
        return [address]


def require_allowed_target(value: str, port: int, networks: list[Network], hosts: set[str]) -> str:
    state = inspect_target(value, port, networks, hosts)
    if state["approval_required"]:
        raise ApprovalRequired(state["target"], port)
    # Pin the validated initial connection address; native redirects still require egress controls.
    return str(resolve_target(state["target"], port, networks)[0])
