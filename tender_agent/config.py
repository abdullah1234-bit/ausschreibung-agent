"""Settings in one place."""

from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "tenders.db"
SAMPLE_DIR = ROOT / "sample_data"
PROFILE_PATH = ROOT / "profile.toml"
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
