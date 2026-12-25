#!/usr/bin/env python3
"""8 sanal öğrenci bilgisayarını (PC-01..PC-08) WebSocket üzerinden simüle eder."""
from __future__ import annotations

import asyncio
import json
import random
import sys

import websockets

SERVER_WS = sys.argv[1] if len(sys.argv) > 1 else "ws://127.0.0.1:8080/ws/agent"
AGENT_TOKEN = "aksu-agent-shared-key-2026"
SAMPLE_PROCS = [
    {"pid": 2012, "name": "WINWORD.EXE", "title": "Ucak_Bakim_Odevi.docx"},
    {"pid": 3440, "name": "chrome.exe", "title": "MEB EBA - Google Chrome"},
    {"pid": 4812, "name": "Code.exe", "title": "main.py - Visual Studio Code"},
]


async def run_mock_pc(index: int) -> None:
    pc_id = f"PC-{index:02d}"
    url = f"{SERVER_WS}/{pc_id}?token={AGENT_TOKEN}"
    locked = True
    usb_write = False

    while True:
        try:
            async with websockets.connect(url) as ws:
                await ws.send(json.dumps({
                    "type": "register",
                    "pc_id": pc_id,
                    "hostname": pc_id,
                    "mac": f"AA:BB:CC:DD:EE:{index:02X}",
                    "ip": f"10.10.0.{100 + index}",
                    "os": "Windows 11 Pro 26H2",
                    "agent_version": "1.0.0-sim",
                }))

                async def reader() -> None:
                    nonlocal locked, usb_write
                    async for raw in ws:
                        msg = json.loads(raw)
                        t = msg.get("type")
                        if t == "session_state":
                            locked = msg.get("status") != "active"
                            usb_write = bool(msg.get("usb_write_enabled", False))
                        elif t == "usb_write_grant":
                            usb_write = bool(msg.get("enabled", False))
                        elif t == "session_end":
                            locked = True
                            usb_write = False

                read_task = asyncio.create_task(reader())
                try:
                    while True:
                        await ws.send(json.dumps({
                            "type": "heartbeat",
                            "pc_id": pc_id,
                            "locked": locked,
                            "cpu_pct": round(random.uniform(6, 38), 1),
                            "ram_pct": round(random.uniform(32, 64), 1),
                            "usb_write_enabled": usb_write,
                            "active_window": "Kilit Ekranı" if locked else SAMPLE_PROCS[index % len(SAMPLE_PROCS)]["title"],
                            "processes": [] if locked else SAMPLE_PROCS,
                        }))
                        await asyncio.sleep(5)
                finally:
                    read_task.cancel()
        except Exception:
            await asyncio.sleep(3)


async def main() -> None:
    print(f"8 sanal öğrenci PC'si bağlanıyor -> {SERVER_WS}")
    # PC-05 bilerek çevrimdışı bırakılabilir veya 7 PC bağlanır (LUMOS 'Connection Lost' görseli için)
    await asyncio.gather(*(run_mock_pc(i) for i in range(1, 9) if i != 5))


if __name__ == "__main__":
    asyncio.run(main())
