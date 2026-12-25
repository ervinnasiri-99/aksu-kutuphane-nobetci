"""Birim testleri: USB guard, power/cleanup, screen_share, hardening, anti_tamper ve watchdog."""
from __future__ import annotations

from pathlib import Path

from agent.anti_tamper import build_tamper_payload, format_tamper_headline
from agent.cleanup import run_cleanup
from agent.hardening import verify_emergency_pin
from agent.power import enforce_banned_apps, execute_power, list_user_processes
from agent.screen_share import ScreenStreamer
from agent.usb_guard import set_usb_write_protect
from service.watchdog_service import build_agent_command


def test_usb_guard_simulation():
    ok_ro, msg_ro = set_usb_write_protect(True)
    ok_rw, msg_rw = set_usb_write_protect(False)
    assert ok_ro and "1" in msg_ro
    assert ok_rw and "0" in msg_rw


def test_power_and_processes():
    ok, msg = execute_power("shutdown", dry_run=True)
    assert ok and "shutdown" in msg
    ok_bad, _ = execute_power("invalid_cmd", dry_run=True)
    assert not ok_bad
    assert isinstance(list_user_processes(limit=5), list)
    assert enforce_banned_apps(["__definitely_nonexistent_game_999.exe"]) == []


def test_cleanup_isolated_home_and_git_protection(tmp_path: Path):
    desktop = tmp_path / "Desktop"
    downloads = tmp_path / "Downloads"
    git_proj = desktop / "ProtectedRepo"
    (git_proj / ".git").mkdir(parents=True)
    downloads.mkdir()
    (desktop / "odev.docx").write_text("test", encoding="utf-8")
    (desktop / "desktop.ini").write_text("keep", encoding="utf-8")
    (downloads / "setup.zip").write_text("zip", encoding="utf-8")

    ok, msg = run_cleanup(
        close_apps=False,
        clear_folders=["Desktop", "Downloads", "../escape_attempt"],
        clear_browsers=False,
        target_home=tmp_path,
    )
    assert ok
    assert not (desktop / "odev.docx").exists()
    assert (desktop / "desktop.ini").exists()
    assert git_proj.exists()
    assert not (downloads / "setup.zip").exists()
    assert "2 dosya/klasör" in msg


def test_hardening_pin_and_anti_tamper(monkeypatch):
    monkeypatch.setenv("AKSU_EMERGENCY_PIN", "4321")
    assert verify_emergency_pin("4321")
    assert not verify_emergency_pin("0000")
    payload = build_tamper_payload("watchdog_restart", "taskkill", "Ali Yılmaz")
    assert payload["type"] == "tamper_alert"
    assert payload["severity"] == "critical"
    assert "Ali Yılmaz" in format_tamper_headline("Ali Yılmaz")


def test_screen_streamer_start_stop():
    sent = []
    streamer = ScreenStreamer(sent.append, interval=0.1)
    streamer.start(notice_seconds=5)
    assert streamer.active
    streamer.stop()
    assert not streamer.active


def test_watchdog_command_builder():
    cmd = build_agent_command(tamper_event="watchdog_restart")
    assert "--tamper-event" in cmd and "watchdog_restart" in cmd
