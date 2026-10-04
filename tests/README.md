# Tests

From the project root:

```bash
python -m pip install -e ".[dev,desktop]"
QT_QPA_PLATFORM=offscreen python -m pytest -q -rs --cov    # 256 tests in 0.3.0, coverage floor 80%
npm ci && npm test                                         # browser VM tests (web_ui_check.cjs)
```

FFmpeg must be on `PATH`, otherwise the recording tests skip. Without PyQt6 (or the Qt system libraries) the desktop tests skip. Always read the `-rs` skip report before claiming something passed.

## Layout

| Path | Contents |
|---|---|
| `conftest.py` | Points `SENTINEL_DATA` and related variables at a temporary directory **before** `server` is imported. Never aim tests at real data. |
| `support.py` | Shared constants and helpers (`H` client header, `PASSWORD`, `login()`) |
| `server/conftest.py` | `client` fixture: API test client with seeded admin/operator/viewer users and a stubbed camera engine |
| `server/` | API, sessions, settings, approvals, RTSP parsing, encoding, installer/launchers, engine and real FFmpeg segments, webcam-agent push endpoints |
| `desktop/conftest.py` | Skips cleanly without PyQt6; provides `qt_app` and desktop `client` fixtures |
| `desktop/` | Login dialog lifetime, 2×2 grid/full view, Settings tab |
| `agent/` | Standalone agent: JSON/INI equivalence, bounds, HTTPS policy, token permissions, capture lifecycle, HTTP status handling |
| `web_ui_check.cjs` | Runs the real browser modules in a Node VM: camera-form approval flows, device-token clearing and stale replies, API error text |

## Notes

- `test_agents.py` includes a synthetic end-to-end run: JPEG push → worker → snapshot → motion → real FFmpeg MP4.
- `test_engine.py::test_real_segment_encoding` needs at least 512 MB free in the temporary directory (the app's own disk-low guard).
- New shared fixtures go in the nearest `conftest.py`. Do not import fixtures between test modules: ruff's unused-import fix would delete them.
- Fake or synthetic capture tests prove software behaviour. They do not prove that a particular camera, Windows driver, USB permission or Raspberry Pi works; test those with owner-authorized equipment.
- Never package real tokens, footage, settings or test runtime folders.

CI (`.github/workflows/tests.yml`) runs:
- A **quality** job: ruff, black, mypy, eslint/prettier and the VM tests.
- **Tests** on Linux and Windows × Python 3.11 and 3.13, with the coverage floor enforced on Linux.
- A wheel build and a dependency audit.

Supplying the workflow is not proof that the hosted jobs ran. See the [current verification report](../docs/maintenance/VERIFICATION-0.3.0.md).
