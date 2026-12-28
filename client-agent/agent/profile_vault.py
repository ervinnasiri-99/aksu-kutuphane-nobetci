"""Öğrenciye özel bulut Profil Kasası (Desktop / Documents / Downloads senkronizasyonu ve yerel temizlik)."""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .cleanup import run_cleanup

ALLOWED_FOLDERS = ("Desktop", "Documents", "Downloads")
BLOCKED_EXTS = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".scr", ".com", ".tmp", ".lnk"}
SKIP_NAMES = {"desktop.ini", "thumbs.db"}
MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
CHUNK_BYTES = 2 * 1024 * 1024


def http_base_from_ws(ws_url: str) -> str:
    parsed = urllib.parse.urlsplit(ws_url)
    scheme = "https" if parsed.scheme == "wss" else "http"
    return f"{scheme}://{parsed.netloc}"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            blk = f.read(65536)
            if not blk:
                break
            h.update(blk)
    return h.hexdigest()


def _http_json(url: str, token: str, method: str = "GET", body: Optional[dict] = None, timeout: int = 20) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": f"Bearer {token}"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _http_bytes(url: str, token: str, method: str = "GET", data: Optional[bytes] = None, timeout: int = 30) -> bytes:
    headers = {"Authorization": f"Bearer {token}"}
    if data is not None:
        headers["Content-Type"] = "application/octet-stream"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _resolve_home(target_home: Optional[Path]) -> Optional[Path]:
    if target_home is not None:
        return Path(target_home)
    if sys.platform != "win32":
        return None
    return Path.home()


def _safe_target_path(home: Path, folder: str, rel_path: str) -> Optional[Path]:
    if folder not in ALLOWED_FOLDERS:
        return None
    parts = [p for p in rel_path.replace("\\", "/").split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        return None
    base = (home / folder).resolve()
    dest = (base.joinpath(*parts)).resolve()
    try:
        dest.relative_to(base)
    except ValueError:
        return None
    return dest


def sync_down(
    http_base: str,
    token: str,
    pc_id: str,
    session_id: int,
    target_home: Optional[Path] = None,
) -> Tuple[bool, int, str]:
    """Wipe local student folders first, then restore only this student's cloud files."""
    home = _resolve_home(target_home)
    if home is None:
        return True, 0, "Profil kasası (Windows dışı simülasyon)."

    # 1. Always start from a clean slate so no previous student's files remain
    run_cleanup(close_apps=False, clear_folders=ALLOWED_FOLDERS, clear_browsers=False, target_home=home)

    q = urllib.parse.urlencode({"pc_id": pc_id, "session_id": session_id})
    try:
        manifest = _http_json(f"{http_base}/api/vault/manifest?{q}", token)
    except Exception as exc:
        return False, 0, f"Profil indirilemedi: {exc}"

    downloaded = 0
    for item in manifest.get("files") or []:
        dest = _safe_target_path(home, item.get("folder", ""), item.get("rel_path", ""))
        if dest is None:
            continue
        try:
            raw = _http_bytes(f"{http_base}/api/vault/file/{item['id']}?{q}", token)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            downloaded += 1
        except Exception:
            continue
    return True, downloaded, f"Profil yüklendi ({downloaded} dosya)."


def scan_local_vault(home: Path) -> List[Tuple[str, str, Path, int]]:
    """Collect eligible local files under Desktop, Documents, Downloads within 50MB/15MB quota."""
    found: List[Tuple[str, str, Path, int]] = []
    total = 0
    for folder in ALLOWED_FOLDERS:
        root = home / folder
        if not root.exists() or not root.is_dir():
            continue
        for p in sorted(root.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            rel = p.relative_to(root).as_posix()
            parts = rel.split("/")
            if any(part.startswith(".") or part.lower() == ".git" for part in parts):
                continue
            if p.name.lower() in SKIP_NAMES or p.suffix.lower() in BLOCKED_EXTS:
                continue
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            if sz > MAX_FILE_BYTES:
                continue
            if total + sz > MAX_TOTAL_BYTES:
                continue
            total += sz
            found.append((folder, rel, p, sz))
    return found


def sync_up_and_wipe(
    http_base: str,
    token: str,
    pc_id: str,
    session_id: int,
    target_home: Optional[Path] = None,
) -> Tuple[bool, int, str]:
    """Upload changed/new files to student's cloud vault, prune deleted ones, then wipe local folders."""
    home = _resolve_home(target_home)
    if home is None:
        return True, 0, "Profil yedeklendi (Windows dışı simülasyon)."

    q = urllib.parse.urlencode({"pc_id": pc_id, "session_id": session_id})
    remote_hashes: Dict[Tuple[str, str], str] = {}
    try:
        manifest = _http_json(f"{http_base}/api/vault/manifest?{q}", token)
        for item in manifest.get("files") or []:
            remote_hashes[(item["folder"], item["rel_path"])] = item.get("sha256", "")
    except Exception:
        remote_hashes = {}

    local_files = scan_local_vault(home)
    uploaded = 0
    keep_list: List[Dict[str, str]] = []

    for folder, rel_path, fpath, size_bytes in local_files:
        keep_list.append({"folder": folder, "rel_path": rel_path})
        try:
            digest = _sha256_file(fpath)
        except OSError:
            continue
        if remote_hashes.get((folder, rel_path)) == digest:
            continue
        try:
            with fpath.open("rb") as f:
                first = True
                while True:
                    chunk = f.read(CHUNK_BYTES)
                    if not chunk and not first:
                        break
                    params = urllib.parse.urlencode({
                        "pc_id": pc_id,
                        "session_id": session_id,
                        "folder": folder,
                        "rel_path": rel_path,
                        "sha256": digest,
                        "append": "false" if first else "true",
                        "total_size": size_bytes,
                    })
                    _http_bytes(f"{http_base}/api/vault/file?{params}", token, method="PUT", data=chunk)
                    first = False
                    if not chunk:
                        break
            uploaded += 1
        except Exception:
            continue

    try:
        _http_json(
            f"{http_base}/api/vault/prune",
            token,
            method="POST",
            body={"pc_id": pc_id, "session_id": session_id, "keep": keep_list},
        )
    except Exception:
        pass

    # Wipe local student folders so next student never sees these files
    run_cleanup(close_apps=True, clear_folders=ALLOWED_FOLDERS, clear_browsers=True, target_home=home)
    return True, uploaded, f"Profil yedeklendi ({uploaded} yeni/güncel dosya) ve yerel temizlendi."
