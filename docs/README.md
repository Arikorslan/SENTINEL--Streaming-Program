# Documentation map · Sentinel 0.3.0

**Developed by Ariko & Arena**

End users start with the illustrated **[PDF user manual](manual/Sentinel-CCTV-User-Manual-0.3.0.pdf)**. Its source and screenshot procedure are in [`manual/`](manual/README.md). Maintainers start with the guide for the component they are changing. Code-level READMEs live alongside each component; keep implementation detail there rather than in the manual.

## Users / operators
- [PDF user manual](manual/Sentinel-CCTV-User-Manual-0.3.0.pdf)
- [Backend and desktop automated setup](guides/AUTOMATED_SETUP.md)
- [User guide](guides/USER_GUIDE.md), [live camera grid](guides/CAMERA_GRID.md), [RTSP URLs](guides/RTSP_URLS.md)
- [Standalone webcam-agent installation, JSON/INI, Windows tasks and Linux systemd](../agent/README.md)
- [HTTPS/VPN deployment](guides/DEPLOYMENT.md)
- [Settings](guides/SETTINGS.md), [setting inventory](reference/SETTINGS_INVENTORY.md)
- [Live-view performance and GPU acceleration](guides/PERFORMANCE.md)
- [Recording troubleshooting](guides/RECORDING_TROUBLESHOOTING.md)

## Maintainers
- [Project structure and upgrades](maintenance/PROJECT_STRUCTURE.md)
- [Code quality: ruff, black, mypy, eslint/prettier, coverage and conventions](maintenance/CODE_QUALITY.md)
- [Backend](../server/README.md), [API routers](../server/api/README.md), [web frontend](../server/web/README.md)
- [Push-device integration](../server/agents/README.md), [desktop client](../desktop/README.md)
- [Architecture/API reference](reference/ARCHITECTURE.md), [security](reference/SECURITY.md)
- [Operations/backup](maintenance/MAINTENANCE.md), [release checks](maintenance/RELEASE_CHECKLIST.md)
- [Current verification and limits](maintenance/VERIFICATION-0.3.0.md), [execution outputs](reports/0.3.0/), [streaming measurements](reports/0.3.0/streaming-measurements.json), [maintainability metrics](reports/0.3.0/metrics.md)
- [Tests](../tests/README.md), [installation tooling](../scripts/README.md), [deployment templates](../deploy/README.md)

## Historical evidence
Verification reports and evidence of superseded releases (0.1.x–0.2.1) are removed when a new release ships, to keep the tree current. The guides above describe the current behaviour; the release history is summarised in the root README.
