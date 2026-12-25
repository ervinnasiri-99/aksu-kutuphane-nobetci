from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SERVER_DIR = Path(__file__).resolve().parents[1]
ADMIN_UI_DIR = ROOT_DIR / "admin-ui"
DATA_DIR = Path(os.environ.get("AKSU_DATA_DIR", str(SERVER_DIR / "data")))
DB_PATH = Path(os.environ.get("AKSU_DB_PATH", str(DATA_DIR / "kutuphane.db")))

HTTP_HOST = os.environ.get("AKSU_HOST", "0.0.0.0")
HTTP_PORT = int(os.environ.get("AKSU_PORT", "8080"))
DISCOVERY_PORT = int(os.environ.get("AKSU_DISCOVERY_PORT", "50999"))

TOKEN_SECRET = os.environ.get("AKSU_TOKEN_SECRET", "aksu-mtal-kutuphane-dev-secret-2026")
AGENT_SECRET = os.environ.get("AKSU_AGENT_SECRET", "aksu-agent-shared-key-2026")
SCHOOL_NAME = "Aksu Uçak Bakım Teknolojileri MTAL"
DEFAULT_PC_COUNT = 8
