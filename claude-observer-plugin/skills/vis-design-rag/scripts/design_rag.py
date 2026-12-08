"""Portable plugin entry point; no subprocess, model call or shell interpolation."""
from pathlib import Path
import sys

# Direct --plugin-dir loading needs no editable installation. Installed/cache
# copies can import agentvast through the launcher's PYTHONPATH or Python env.
source = Path(__file__).resolve().parents[4]
if (source / "agentvast").is_dir():
    sys.path.insert(0, str(source))

from agentvast.design_cases.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
