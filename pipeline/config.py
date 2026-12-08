import os
from pathlib import Path

SITE_BASE = os.environ.get("BELLHAVEN_SITE", "https://analyst-assessment-production.up.railway.app")
API_BASE = os.environ.get("CRM_API_BASE", f"{SITE_BASE}/api/v1")
API_TOKEN = os.environ.get("CRM_API_TOKEN", "")

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("BELLHAVEN_DATA_DIR", ROOT / "data"))
DB_PATH = DATA_DIR / "state.db"
