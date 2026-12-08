"""Load local workflow tools from either source plugins or installed environments."""
from pathlib import Path
import sys

source = Path(__file__).resolve().parents[4]
if (source / "agentvast").is_dir():
    sys.path.insert(0, str(source))

from agentvast.visualization.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
