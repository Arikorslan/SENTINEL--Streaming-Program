# Optional Linux startup

`sentinel-webcam-agent.service` is a systemd template, not installed automatically. It runs the owner-authorized webcam agent as a dedicated non-root account with explicit video access. Copy code to its final path and create the venv there; edit configuration/log paths before enabling.

`enable --now` deliberately starts capture now and at boot. `disable --now` stops capture and removes automatic boot activation. `KillMode=control-group` also stops capture subprocesses; `RestartPreventExitStatus=2` prevents restart loops after token rejection. See the complete [installation and removal instructions](../README.md).
