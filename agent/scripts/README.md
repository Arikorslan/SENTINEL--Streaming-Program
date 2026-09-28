# Local client scripts

`setup.sh` / `setup.ps1` create a venv inside the adjacent `agent/` folder and install only its requirements. They do not capture or register startup. `start.sh` / `start.ps1` intentionally launch capture using the supplied configuration (default `agent/config.json`). Windows `.bat` wrappers call those PowerShell scripts.

`register-task.ps1` is an optional explicit owner action: validate config/token, then register a clearly named current-user Task Scheduler job for sign-in. `-WhatIf` previews registration. Registration does not start the task immediately; existing tasks are not silently overwritten. Paths are quoted for spaces.

Follow the full [agent guide](../README.md), including token ACLs, owner consent, manual verification and stop/remove commands. Do not add hidden persistence, SYSTEM startup, shell-command handling or automatic permission bypasses.
