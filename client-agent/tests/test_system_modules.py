"""Birim testleri: USB guard, power/cleanup, screen_share, hardening, anti_tamper ve watchdog."""
from __future__ import annotations

from pathlib import Path

from agent.anti_tamper import build_tamper_payload, format_tamper_headline
from agent.cleanup import run_cleanup
from agent import hardening
from agent.hardening import get_agent_secret, set_synced_pin_hash, verify_emergency_pin
from agent.power import enforce_banned_apps, execute_power, list_user_processes
from agent.screen_share import ScreenStreamer
from agent.usb_guard import set_usb_write_protect
from service.watchdog_service import build_agent_command


def test_usb_guard_simulation():
    ok_ro, msg_ro = set_usb_write_protect(True)
    ok_rw, msg_rw = set_usb_write_protect(False)
    if ok_ro:
        assert "1" in msg_ro
        assert ok_rw and "0" in msg_rw
    else:
        assert "yetkisi" in msg_ro.lower() or "kayıt defteri" in msg_ro.lower()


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


def test_hardening_pin_and_anti_tamper(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(hardening, "_synced_pin_hash", "")
    monkeypatch.setattr(hardening, "SECRET_CONFIG_PATH", tmp_path / "secret.json")
    monkeypatch.setenv("AKSU_EMERGENCY_PIN", "4321")
    assert verify_emergency_pin("4321")
    assert not verify_emergency_pin("0000")

    # Server-synced PBKDF2-SHA256 hash overrides env fallback & persists to secret.json
    import hashlib
    salt = "00112233445566778899aabbccddeeff"
    dk = hashlib.pbkdf2_hmac("sha256", b"9876", bytes.fromhex(salt), 120_000).hex()
    set_synced_pin_hash(f"pbkdf2_sha256${salt}${dk}")
    assert verify_emergency_pin("9876")
    assert not verify_emergency_pin("4321")

    # Secret config fallback when env var is unset
    secret_file = tmp_path / "secret.json"
    secret_file.write_text('{"agent_secret": "acl-protected-key"}', encoding="utf-8")
    monkeypatch.delenv("AKSU_AGENT_SECRET", raising=False)
    assert get_agent_secret(secret_file) == "acl-protected-key"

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


def test_smart_tamper_detector():
    from agent.tamper_detector import TamperDetector

    det = TamperDetector(cooldown_seconds=0.0)
    # System bypass tool detected
    hit = det.check_processes(proc_iter=[{"pid": 99999, "name": "taskmgr.exe"}])
    assert hit is not None and hit[0] == "tamper_tool"

    # Exempt tool is allowed (e.g., teacher enabled cmd.exe for coding class)
    assert det.check_processes(exempt_tools=["cmd.exe"], proc_iter=[{"pid": 99998, "name": "cmd.exe"}]) is None

    # Banned app detected
    hit_game = det.check_processes(banned_apps=["steam.exe"], proc_iter=[{"pid": 99997, "name": "STEAM.EXE"}])
    assert hit_game is not None and hit_game[0] == "banned_app"

    # Clock tamper (>60s jump) detected
    base_wall = 1_700_000_000.0
    base_mono = 100.0
    det._clock_baseline = base_wall - base_mono
    assert det.check_clock_tamper(wall_now=base_wall + 10, mono_now=base_mono + 10) is None
    hit_clk = det.check_clock_tamper(wall_now=base_wall - 600, mono_now=base_mono + 15)
    assert hit_clk is not None and hit_clk[0] == "clock_tamper"

    # Repeated focus steals over lock screen
    for i in range(3):
        assert det.record_focus_steal(now_m=10.0 + i * 0.5) is None
    hit_focus = det.record_focus_steal(now_m=12.0)
    assert hit_focus is not None and hit_focus[0] == "focus_tamper"
