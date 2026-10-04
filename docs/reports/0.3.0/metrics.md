# Maintainability metrics · 0.3.0

Measured 2026-10-04 with radon 6.0.1 over `server/`, `desktop/` and `agent/`. Radon bands: complexity A 1–5, B 6–10, C 11–20, D 21–30; maintainability index A above 19, B 10–19, C below 10.

| Metric | 0.3.0 |
|---|---|
| Functions at complexity D or worse | 0 |
| Functions at complexity C | 11 (largest 16) |
| Average complexity | A (3.48) |
| Files below maintainability grade A | 0 |
| Lowest maintainability index | server/engine.py - A (19.06) |
| Source lines (SLOC) | 5892 |

Functions at grade C (all ≤ 20; refactor candidates, not defects):

```
server/engine.py
    M 293:4 Worker.record - C (12)
    M 446:4 Worker.run - C (11)
server/logging_setup.py
    F 69:0 clear_application_logs - C (12)
server/target_policy.py
    F 62:0 address_allowed_to_approve - C (13)
    F 112:0 resolve_target - C (13)
server/agents/frames.py
    F 47:0 _segments - C (12)
    F 87:0 dimensions - C (11)
server/api/agents.py
    F 181:0 deliver_frame - C (11)
server/api/stream.py
    F 71:0 frames - C (11)
desktop/dialogs.py
    F 123:0 ask_camera - C (12)
agent/main.py
    F 36:0 run - C (16)
```
