"""Standalone launcher; also works when only the agent/ directory is distributed."""

from pathlib import Path
import sys
import multiprocessing

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from agent.main import main

    multiprocessing.freeze_support()
    raise SystemExit(main())
