"""Administrator camera workflows: add cameras and manage approved destinations.

Enrollment order: check destination → owner approves if it is new → save approval → create
camera. Camera passwords and URL tokens are wiped from memory once the flow ends and are never
shown in an approval prompt.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .dialogs import ask_camera, ask_host, ask_yes_no, choose_allowed_host

if TYPE_CHECKING:
    from .main import Client

APPROVAL_TEXT = (
    "Allow this backend to connect to {target} on RTSP port {port}?\n\n"
    "Approve only cameras or stream providers you trust and are authorized to use. "
    "Only this exact host/IP and port will be saved, and the approval will survive restarts.\n\n"
    "The camera password and URL token are not stored in the approval list. "
    "Approval does not bypass the provider’s login/token requirements."
)


class CameraAdmin:
    def __init__(self, client: Client) -> None:
        self.client = client

    def add_camera(self) -> None:
        if self.client.require_admin():
            self.client.request(
                "/camera-defaults",
                done=lambda result: (
                    self.client.open_camera_form(result) if result is not None else None
                ),
            )

    def open_camera_form(self, defaults: dict) -> None:
        if not self.client.require_admin():
            return
        data = ask_camera(self.client, defaults)
        if data is not None:
            self.enroll_camera(data)

    def enroll_camera(self, data: dict) -> None:
        client = self.client
        if not client.require_admin():
            return
        generation = client.generation

        def still_signed_in() -> bool:
            return generation == client.generation and bool(client.token)

        def create_camera() -> None:
            if still_signed_in():
                client.request(
                    "/cameras",
                    "POST",
                    data,
                    lambda result: client.load_cameras() if result else None,
                )
            data.clear()

        def approved(response: Any) -> None:
            if response is not None:
                create_camera()
            else:
                data.clear()

        def checked(result: Any) -> None:
            if result is None:
                data.clear()
                return
            if not result.get("approval_required"):
                create_camera()
                return
            target, port = result["target"], result["port"]
            accepted = ask_yes_no(
                client,
                "Approve camera destination?",
                APPROVAL_TEXT.format(target=target, port=port),
            )
            if not accepted or not still_signed_in():
                data.clear()
                client.error("Camera enrollment cancelled; no new destination was approved.")
                return
            client.request(
                "/camera-targets/approve",
                "POST",
                {"target": target, "port": port, "confirmed": True},
                approved,
            )

        client.request("/camera-targets/check", "POST", data, checked)

    def approve_host(self) -> None:
        client = self.client
        if client.role != "admin" or not client.token:
            return
        answer = ask_host(client)
        if answer is None:
            return
        target, port = answer

        def checked(result: Any) -> None:
            if result is None:
                return
            question = (
                f"Allow {result['target']} on RTSP port {result['port']}? "
                "Approve only destinations you trust and are authorized to access."
            )
            if ask_yes_no(client, "Approve host / IP?", question):
                client.request(
                    "/camera-targets/approve",
                    "POST",
                    {"target": result["target"], "port": result["port"], "confirmed": True},
                    lambda response: self.show_allowed_hosts() if response else None,
                )

        client.request(
            "/camera-targets/check",
            "POST",
            {"name": "Approval check", "host": target, "port": port},
            checked,
        )

    def show_allowed_hosts(self) -> None:
        client = self.client
        if not client.require_admin():
            return

        def loaded(result: Any) -> None:
            if result is None:
                return
            entry = choose_allowed_host(client, result)
            if entry is None:
                return
            question = (
                f"Forget {entry['target']}:{entry['port']} for future enrollment? "
                "Existing cameras will not be stopped."
            )
            if ask_yes_no(client, "Forget saved approval?", question):
                client.request(
                    "/camera-targets/" + entry["id"],
                    "DELETE",
                    done=lambda response: self.show_allowed_hosts() if response else None,
                )

        client.request("/camera-targets", done=loaded)
