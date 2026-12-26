"""Settings in one place."""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "tenders.db"
SAMPLE_DIR = ROOT / "sample_data"
PROFILE_PATH = ROOT / "profile.toml"
RUNS_PATH = ROOT / "data" / "runs.db"  # where the workflow saves its runs
BIDS_DIR = ROOT / "data" / "bids"  # approved bid drafts
DOCUMENTS_DIR = ROOT / "data" / "documents"  # one folder with PDFs for each tender
EVAL_DIR = ROOT / "eval"

TED_URL = "https://api.ted.europa.eu/v3/notices/search"
TED_PAGE_SIZE = 250  # the most TED allows in one call
PORTAL_URL = "https://oeffentlichevergabe.de/api/notice-exports"
PORTAL_DAYS = 14  # how many past days to load by default

# CPV is the EU's code list for "what is being bought".
# 72... = IT services, 48... = software.
CPV_PREFIXES = ("72", "48")

BERLIN = ZoneInfo("Europe/Berlin")
TIMEOUT_SECONDS = 120

# --- Reading tender documents ---
# Your API key lives in a file named .env, which git ignores. Never put it in the code.
_env = ROOT / ".env"
if _env.exists():
    for _line in _env.read_text(encoding="utf-8-sig").splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _name, _value = _line.split("=", 1)
            os.environ.setdefault(_name.strip(), _value.strip().strip("\"'"))

MODEL = os.getenv("TENDER_MODEL", "gemini-3.5-flash-lite")
CACHE_DIR = ROOT / "data" / "cache"
PART_CHARS = 16_000  # about 6 to 8 pages. Models miss things when they get too much at once
MAX_CALLS = 10  # per tender. Longer documents get bigger parts, not more calls
DOCUMENTS_EVAL_DIR = EVAL_DIR / "documents"
