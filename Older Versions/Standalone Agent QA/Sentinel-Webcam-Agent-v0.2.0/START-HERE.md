# Sentinel Webcam Agent 0.2.0

Developed by Ariko & Arena

Open **agent/README.md** for JSON/INI settings, token enrollment, manual launch and optional Windows Task Scheduler/Linux systemd setup.

The backend must be upgraded to Sentinel 0.2.0 first. Register a device in its Devices tab and privately save the one-time token. No backend/Qt installation is required on this client device. The setup scripts install dependencies only; launching it intentionally auto-captures its first available configured webcam. Devices without webcams send status only.

Install/run only with the device owner/users’ authorization and knowledge. Physical webcams and Windows/systemd startup require target-system acceptance testing; this is not a lossless/evidentiary NVR.
