#!/usr/bin/env python3
"""
Aksu Uçak Bakım Teknolojileri MTAL — 8 Öğrenci PC Paralel SSH Filo Yöneticisi
Kullanım:
  python3 scripts/fleet.py scan                       # Ağdaki SSH açık öğrenci PC'lerini bul
  python3 scripts/fleet.py status                     # Tüm PC'lerin kurulum/Office/servis durumunu göster
  python3 scripts/fleet.py run "<PowerShell komutu>"  # Tüm PC'lerde paralel PowerShell çalıştır
"""
from __future__ import annotations

import concurrent.futures
import json
import socket
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

FLEET_FILE = Path(__file__).resolve().parent / "fleet.json"
SSH_USER = "Yonetici"
SUBNET_PREFIX = "192.168.1."


def _check_ssh(ip: str, timeout: float = 0.4) -> str | None:
    try:
        with socket.create_connection((ip, 22), timeout=timeout):
            return ip
    except OSError:
        return None


def scan_fleet() -> List[str]:
    print(f"Ağ taranıyor ({SUBNET_PREFIX}1-254, TCP 22)...")
    candidates = [f"{SUBNET_PREFIX}{i}" for i in range(2, 255) if i != 120]
    found: List[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
        for res in ex.map(_check_ssh, candidates):
            if res:
                found.append(res)
    found.sort(key=lambda ip: int(ip.split(".")[-1]))
    FLEET_FILE.write_text(json.dumps({"user": SSH_USER, "hosts": found}, indent=2), encoding="utf-8")
    print(f"Bulunan {len(found)} PC ({FLEET_FILE.name} kaydedildi): {', '.join(found) or 'Yok'}")
    return found


def load_hosts() -> List[str]:
    if FLEET_FILE.exists():
        data = json.loads(FLEET_FILE.read_text(encoding="utf-8"))
        hosts = data.get("hosts") or []
        if hosts:
            return hosts
    return scan_fleet()


def ssh_exec(ip: str, ps_command: str, timeout: int = 120) -> Tuple[str, int, str]:
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=no",
        "-o", "ConnectTimeout=5",
        f"{SSH_USER}@{ip}",
        ps_command,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        out = (res.stdout + "\n" + res.stderr).strip()
        return ip, res.returncode, out
    except subprocess.TimeoutExpired:
        return ip, 124, "TIMEOUT"
    except Exception as exc:
        return ip, 1, str(exc)


def run_parallel(ps_command: str) -> None:
    hosts = load_hosts()
    if not hosts:
        print("Hiçbir PC bulunamadı. Önce PC'lerde enable-remote-ssh.ps1 çalıştırın.")
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hosts)) as ex:
        futs = [ex.submit(ssh_exec, ip, ps_command) for ip in hosts]
        for fut in concurrent.futures.as_completed(futs):
            ip, code, out = fut.result()
            status = "OK" if code == 0 else f"ERR({code})"
            print(f"\n=== [{ip}] {status} ===")
            print(out or "(çıktı yok)")


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1].lower()
    if cmd == "scan":
        scan_fleet()
    elif cmd == "status":
        ps = (
            "$o365 = Test-Path 'C:\\Program Files\\Microsoft Office\\root\\Office16\\WINWORD.EXE';"
            "$ag = (Get-ScheduledTask -TaskName 'AksuKutuphaneWatchdog' -ErrorAction SilentlyContinue) -ne $null;"
            "$log = if (Test-Path 'C:\\ProgramData\\AksuKutuphane\\install.log') { (Get-Content 'C:\\ProgramData\\AksuKutuphane\\install.log' -Tail 2) -join ' | ' } else { 'log yok' };"
            "Write-Output \"PC=$env:COMPUTERNAME | Office365=$o365 | Agent=$ag | Log=$log\""
        )
        run_parallel(ps)
    elif cmd == "run" and len(sys.argv) >= 3:
        run_parallel(" ".join(sys.argv[2:]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
