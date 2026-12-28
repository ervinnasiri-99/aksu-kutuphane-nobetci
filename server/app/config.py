from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SERVER_DIR = Path(__file__).resolve().parents[1]
ADMIN_UI_DIR = ROOT_DIR / "admin-ui"
IS_VERCEL = bool(os.environ.get("VERCEL"))
_DEFAULT_DATA_DIR = "/tmp/aksu-data" if IS_VERCEL else str(SERVER_DIR / "data")
DATA_DIR = Path(os.environ.get("AKSU_DATA_DIR", _DEFAULT_DATA_DIR))
DB_PATH = Path(os.environ.get("AKSU_DB_PATH", str(DATA_DIR / "kutuphane.db")))
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
CRON_SECRET = os.environ.get("CRON_SECRET", "").strip()

HTTP_HOST = os.environ.get("AKSU_HOST", "0.0.0.0")
HTTP_PORT = int(os.environ.get("AKSU_PORT", "8080"))
DISCOVERY_PORT = int(os.environ.get("AKSU_DISCOVERY_PORT", "50999"))

TOKEN_SECRET = os.environ.get("AKSU_TOKEN_SECRET", "aksu-mtal-kutuphane-dev-secret-2026")
AGENT_SECRET = os.environ.get("AKSU_AGENT_SECRET", "aksu-agent-shared-key-2026")
DEFAULT_ADMIN_PASSWORD = os.environ.get("AKSU_ADMIN_PASSWORD", "aksu2026")
DEFAULT_DUTY_PASSWORD = os.environ.get("AKSU_DUTY_PASSWORD", "nobetci2026")
SCHOOL_NAME = "Aksu Uçak Bakım Teknolojileri MTAL"
DEFAULT_PC_COUNT = 8
