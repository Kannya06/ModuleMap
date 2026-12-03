"""Central configuration for CodeScope."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "codescope.db"

# Upload / extraction limits (protect against zip bombs and huge projects).
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_EXTRACTED_BYTES = 200 * 1024 * 1024
MAX_ZIP_ENTRIES = 5000
MAX_PY_FILE_BYTES = 2 * 1024 * 1024

# Directory names never scanned or extracted.
IGNORED_DIRS = frozenset({
    "__pycache__", ".git", ".venv", "venv", "env", ".env", "site-packages",
    "node_modules", ".tox", ".mypy_cache", ".pytest_cache", ".idea",
    ".vscode", "__MACOSX",
})

# A module is a "hub" when in-degree + out-degree reaches this value.
HUB_MIN_DEGREE = 3

# Cap on simple cycles enumerated (large SCCs can contain exponentially many).
MAX_CYCLES_REPORTED = 100
