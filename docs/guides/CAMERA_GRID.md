# PyQt6 camera grid and full view — 0.1.5

## Four slots per grid

The **Live overview** tab always contains a **2×2 grid**, including when there are no cameras. Each slot is either:

- An enrolled camera with fresh live preview frames, marked **LIVE**.
- An enrolled camera with no usable frame, marked **Unavailable** with a source/credentials hint.
- An unused slot, marked **Unavailable — No camera assigned to this slot**.

Empty slots do not open a camera view and never make stream requests. Enrolled offline cameras can still open their detail view so their controls/status are accessible. Cameras use the backend's returned order (currently name-sorted), rather than manual drag-and-drop assignment. There is no persistent manual slot arrangement in this version.

## Multiple grids

Use **Previous grid / Next grid** to move through groups of four. For example, six cameras appear as four cameras on grid 1, then two cameras plus two empty slots on grid 2. Buttons are disabled at the first/last page. The existing backend camera-count limit is unchanged (`SENTINEL_MAX_CAMERAS`, default 8).

## Open and return

Click a populated feed or its **↗** button to open one camera in full view. Keyboard users can focus a feed and press Enter or Space. In full view, select **Back to grid** or press **Escape** to return to the same grid page. This is a single-camera view inside the dashboard, not a switch into OS-level fullscreen. Maximize the app window for the largest display.

If a selected camera is removed while viewing it, the next metadata refresh returns to a valid grid page. Refreshes preserve selection/page where possible. Signing out clears the live-frame cache and resets the grid.

## Controls

Recording, motion and AI switches, plus ONVIF movement/zoom/stop controls, are shown under the full-view feed for authorized operators/administrators. Viewer accounts can navigate feeds but cannot issue control commands. USB cameras do not show ONVIF controls.

Moving controls out of the grid keeps each tile primarily for viewing. Existing server-side authorization remains in force; hiding controls is not the permission boundary.

## Stream behavior

Since 0.3.0 each visible tile receives an authenticated MJPEG stream (`/api/cameras/{id}/stream`, up to *Live stream max FPS*, default 15) in both dashboards, with up to four streams per browser or desktop client; further tiles and any client that cannot stream fall back to authenticated JPEG snapshots (about 2–3 per second). It does not add WebRTC, direct RTSP playback, audio or mainstream switching. Full view enlarges the available decoded preview rather than increasing the backend capture resolution. See [PERFORMANCE.md](PERFORMANCE.md).

- Grid view requests only its visible cameras (at most four).
- Full view requests only the selected camera (one).
- Other tabs/minimized windows pause frame polling.
- Only one snapshot request per camera is in flight; timeout is five seconds.
- Failed/invalid responses clear that feed to **Unavailable**.
- Cached frames older than ten seconds on the client are cleared instead of remaining marked live.
- A late response from a hidden page cannot overwrite a tile assigned to another camera.
- Frames are letterboxed as necessary; resizing does not stretch their aspect ratio.

A stream rejected by its provider (for example, `401 Unauthorized`) correctly remains **Unavailable** in either layout. This UI change does not bypass or repair invalid stream credentials.

## Update and tests

Stop the old desktop/backend, back up your data, extract the updated source over the project without deleting the data/key, rerun your setup script if necessary, and use `start-desktop.bat` / `start-desktop.sh`. The new `desktop/live_view.py` file must be included; updating `main.py` alone is insufficient. There is no database migration for this layout change.

Run optional GUI checks on a host with the desktop dependencies installed:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_desktop_grid.py tests/test_desktop_login.py
```

On Windows PowerShell, set `$env:QT_QPA_PLATFORM="offscreen"` before running that Python command. Normal desktop use should **not** set the offscreen platform. The final full suite included 90 passing tests. Native remote-desktop navigation was also exercised against the actual running Qt app. Screenshots show an unavailable real source and empty slots, not fake camera feeds.
