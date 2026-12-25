"""Aksu Uçak Bakım Teknolojileri MTAL — Watchdog Servisi."""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

CLEAN_EXIT_SENTINEL = Path(os.environ.get("AKSU_CLEAN_EXIT_FILE", r"C:\ProgramData\AksuKutuphane\clean_exit.flag"))
RESTART_DELAY_SECONDS = 2


def build_agent_command(tamper_event: str = "") -> list[str]:
    exe = os.environ.get("AKSU_AGENT_EXE", "").strip()
    cmd = [exe] if (exe and Path(exe).exists()) else [sys.executable, "-m", "agent"]
    if os.environ.get("AKSU_ALLOW_INSECURE", "").lower() in ("1", "true", "yes"):
        cmd.append("--allow-insecure")
    if tamper_event:
        cmd.extend(["--tamper-event", tamper_event])
    return cmd


def run_watchdog(max_restarts: int = 0) -> None:
    restarts = 0
    pending_tamper = ""
    while True:
        if CLEAN_EXIT_SENTINEL.exists():
            CLEAN_EXIT_SENTINEL.unlink(missing_ok=True)
            break
        proc = subprocess.Popen(build_agent_command(tamper_event=pending_tamper))
        pending_tamper = ""
        exit_code = proc.wait()
        if CLEAN_EXIT_SENTINEL.exists() or exit_code == 0:
            break
        pending_tamper = "watchdog_restart"
        restarts += 1
        if max_restarts > 0 and restarts >= max_restarts:
            break
        time.sleep(RESTART_DELAY_SECONDS)


if __name__ == "__main__":
    run_watchdog()
