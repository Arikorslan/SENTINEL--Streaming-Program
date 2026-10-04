# Code quality: tools and conventions

Since 0.2.1, every change has to pass the same checks locally and in CI (`.github/workflows/tests.yml`). The tool versions are pinned: Python tools in the `dev` extra of `pyproject.toml`, JavaScript tools in `package.json`/`package-lock.json`.

## One-time setup

```bash
python -m pip install -e ".[dev,desktop]"   # pytest, pytest-cov, ruff, black, mypy (+ PyQt6 for desktop tests)
npm ci                                      # eslint, prettier (development only; Sentinel never needs Node to run)
```

## Before every commit

```bash
black server desktop agent tests scripts           # format Python
ruff check server desktop agent tests scripts      # lint (add --fix for safe autofixes)
mypy                                               # type-check (paths come from pyproject.toml)
npm run format && npm run lint && npm test         # browser JS: prettier, eslint, VM tests
python -m pytest -q --cov                          # tests + 75% coverage floor
```

On Linux, set `QT_QPA_PLATFORM=offscreen` for the desktop tests. FFmpeg must be on `PATH`, otherwise the recording tests skip. Always read the skip list (`-rs`) before you claim recording works.

## Rules the tools enforce

| Tool | Configuration | What it guarantees |
|---|---|---|
| black | line length 100 | One formatting style, so diffs show only real changes |
| ruff | E, W, F, B, BLE, I, UP, S; E501 at 100 chars | Readable lines, sorted imports, no unused code, no bare/blind `except` without a reason, bandit-style security checks |
| mypy | Python 3.11 target, `check_untyped_defs`, `no_implicit_optional`, `warn_unused_ignores` | Type errors are caught before runtime, and so are stale `# type: ignore` comments |
| eslint + prettier | `eslint.config.mjs`, `.prettierrc.json` | Browser modules stay small, formatted, and free of undeclared globals |
| pytest-cov | `fail_under = 80` (0.3.0 measured 81.7%; 0.2.1 78.5%) | Coverage can only go up; raise the floor when it improves |

## Conventions

**Type hints**
- Annotate every new function: its parameters and its return type.
- Use `X | None` and built-in generics (`list[str]`, `dict[str, Any]`).
- **Exception: FastAPI route handlers do not get a return annotation.** FastAPI treats it as a `response_model` and would filter the response. Dependencies and helpers are annotated as normal.
- Python 3.11 must keep working. Do not write annotations that are evaluated at runtime and use classes that only became classes later. For example, `threading.Lock` is a factory function before 3.13, so `threading.Lock | None` crashes at import on 3.11. Use `from __future__ import annotations` in such modules.
- CI runs the tests on 3.11 *and* 3.13 for this reason.

**Exceptions**
- Catch the narrowest exception that can actually occur, e.g. `cv2.error`, `OSError`, `ValueError` or `httpx.HTTPError`.
- Convert library errors into domain errors at the boundary. For example, `frames.decode` wraps `cv2.error` in `ValueError`, and the API turns that into HTTP 422.
- Broad `except Exception` is allowed only at a worker or request boundary that must keep running. Mark it with `# noqa: BLE001 - <reason>` and log it.
- **Never log exception messages or tracebacks from camera code.** They can contain RTSP credentials. Log `error_type=type(exc).__name__` through `logging_setup.event(...)` instead.

**Time, assertions and processes (cross-platform rules, 0.3.0)**
- Measure intervals, timeouts, cooldowns and freshness with `time.monotonic()`. Use `time.time()` only for values that are stored or shown (database timestamps, recording start times). A wall-clock change (NTP, manual, daylight-saving bugs) must never stall live view or suppress alerts. Use `float("-inf")` for "never happened"; monotonic time can be small just after boot.
- No `assert` for runtime logic: `python -O` removes it. Narrow optional values with an explicit `if x is None: return`.
- Every `subprocess` call passes a fixed argument list (never `shell=True`), a `timeout`, and `creationflags=NO_WINDOW` (from `recording_tools`), so no console window flashes on Windows.
- Open text files with an explicit `encoding="utf-8"`; Windows defaults to a legacy code page.
- Hardware acceleration must degrade to the CPU on every failure path. Test the fallback with fakes, because CI has no GPU.
- OpenCV `grab()`/`retrieve()` must run on one thread. Never release a `VideoCapture` while another thread may be blocked reading it.

**Qt (desktop)**
- The PyQt6 stubs mark most getters (`statusBar()`, `item()`) as Optional. For `desktop.*`, mypy therefore disables `union-attr` and `override` (see `pyproject.toml`).
- Still guard values that really can be `None`, such as a table cell that may be empty or a failed network reply.
- Keep network work asynchronous. Callbacks must check the session generation before they touch widgets.

**Browser JavaScript (`server/web/js/`)**
- Plain scripts, loaded in a fixed order with `defer`. There is no bundler and no inline handlers; the CSP is `script-src 'self'`.
- Each module owns one area; see `server/web/README.md`.
- To add a module: list it in `index.html` in dependency order, and declare any functions it uses from other modules in its `/* global ... */` header comment (eslint `no-undef` enforces this). `api/web.py` serves `js/*.js` automatically.

**Size guidelines**
- Aim for functions of radon grade B or better (complexity ≤ 10). Grade D or worse needs a refactor before it is merged.
- Split modules that grow past roughly 400 lines or mix responsibilities.

## Suppressions

Every `# noqa` or `# type: ignore` must name the rule *and* give the reason on the same line, e.g. `# noqa: S603 - fixed argument list, no shell`. mypy reports ignores that are no longer needed (`warn_unused_ignores`); delete them.

## Real-browser and Qt checks (manual, before a release)

`scripts/qa/` contains Playwright and Qt scripts that run against a **disposable** backend and admin account. See `scripts/README.md`. They are not part of CI because they need Chromium and a running server.
