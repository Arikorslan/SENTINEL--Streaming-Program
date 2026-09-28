# Documentation map · Sentinel 0.2.0

**Developed by Ariko & Arena**

Start with the guide for the component you are changing or operating. Code-level READMEs live alongside each component; avoid adding another large monolithic manual to explain everything.

## Users / operators
- [Backend and desktop automated setup](guides/AUTOMATED_SETUP.md)
- [User guide](guides/USER_GUIDE.md), [live camera grid](guides/CAMERA_GRID.md), [RTSP URLs](guides/RTSP_URLS.md)
- [Standalone webcam-agent installation, JSON/INI, Windows tasks and Linux systemd](../agent/README.md)
- [HTTPS/VPN deployment](guides/DEPLOYMENT.md)
- [Settings](guides/SETTINGS.md), [setting inventory](reference/SETTINGS_INVENTORY.md)
- [Recording troubleshooting](guides/RECORDING_TROUBLESHOOTING.md)

## Maintainers
- [Project structure and migration](maintenance/PROJECT_STRUCTURE.md)
- [Backend](../server/README.md), [API routers](../server/api/README.md), [web frontend](../server/web/README.md)
- [Push-device integration](../server/agents/README.md), [desktop client](../desktop/README.md)
- [Architecture/API reference](reference/ARCHITECTURE.md), [security](reference/SECURITY.md)
- [Operations/backup](maintenance/MAINTENANCE.md), [release checks](maintenance/RELEASE_CHECKLIST.md)
- [Current verification and limits](maintenance/VERIFICATION-0.2.0.md)
- [Tests](../tests/README.md), [installation tooling](../scripts/README.md), [deployment templates](../deploy/README.md)

## Historical evidence
`archive/0.1.9/` contains prior screenshots, dependency scans and verification notes. They are retained for traceability, **not evidence that 0.2.0 or a current dependency install passed those old checks**. The separately delivered 0.1.9 PDF/Word manuals remain historical; use this documentation for the new Devices/agent workflow.
