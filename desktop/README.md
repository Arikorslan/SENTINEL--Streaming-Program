# Native PyQt6 dashboard

`main.py` composes the window, asynchronous QNetworkAccessManager requests and tab refresh/actions. `live_view.py` owns the four-slot camera wall and full-view presentation. `settings_panel.py` owns validated runtime preferences. `devices_panel.py` owns admin device enrollment/status/rotation/revoke/removal and the one-time credential dialog.

Launch from the root helpers, `sentinel-desktop`, or `python -m desktop.main`. Do not execute package modules as loose files. The backend URL remains configurable; there is no local camera capture in this dashboard. Agent webcams appear through the same redacted camera/snapshot API as other camera types.

Keep GUI work on the Qt thread and network work asynchronous. Preserve the login-dialog lifetime fix: copy required field values before asynchronous callbacks, never dereference deleted widgets. Clear camera/device state on sign-out; callbacks must respect the current session generation. All endpoint privileges are enforced by the backend even if a client UI hides an action.

Device credentials are displayed only after enrollment/rotation. The read-only field is cleared before the dialog is deleted. Never put them in QSettings, crash reports, command-line arguments or HTTP URLs. Deleting a device keeps finalized recordings; make that distinction clear in confirmation dialogs.

Linux offscreen tests are not Windows desktop, camera-driver or video-playback qualification. Run real target-OS acceptance with valid HTTPS, session expiry, revoked devices, grid/full-view transitions, actual camera recordings and stop/start behavior. See [client installation](../docs/guides/AUTOMATED_SETUP.md) and [agent deployment](../agent/README.md).
