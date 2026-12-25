"""Student-facing state transitions, exercised with native Tk widgets."""

import queue
import subprocess
import sys
import time

import pytest

from student.kiosk_ui import Window
from student.setup_ui import Setup
from student.ws_client import Client


def test_student_entrypoint_is_independent():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import student.__main__, sys; print(sorted(k for k in sys.modules if k.startswith('agent.')))",
        ],
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    assert result.stdout.strip() == "[]"


def state(sid=12, seconds=600, **kwargs):
    return {
        "type": "session_state",
        "status": "active",
        "session_id": sid,
        "remaining_seconds": seconds,
        **kwargs,
    }


@pytest.fixture
def online(root):
    return Window(
        root, "PC-02", Client("PC-02", "ws://localhost", "test"), queue.Queue()
    )


def test_refresh_does_not_erase_number_or_choice(online):
    ui = online
    ui.number.insert(0, "0123")
    ui.minutes.set(80)
    ui.message({"type": "session_state", "status": "locked"})
    assert ui.number.get() == "0123" and ui.minutes.get() == 80
    ui.login()
    request = ui.outbox.get_nowait()
    assert not ui.number.get()
    assert ui.submit["state"] == "disabled"
    ui.message(
        {
            "type": "request_result",
            "request_type": "session_request",
            "request_id": request["request_id"],
            "decision": "rejected",
        }
    )
    assert ui.submit["state"] == "normal"


@pytest.mark.parametrize("kind", ["usb_write_request", "extend_request"])
def test_preserve_draft_in_same_session_only(online, kind):
    ui = online
    ui.message(state())
    ui.open_form(kind)
    ui.reason.insert(0, "Ödev dosyam")
    if kind == "usb_write_request":
        ui.drive.delete(0, "end")
        ui.drive.insert(0, "F:")
    else:
        ui.minutes.set(10)
    draft = ui.draft()
    ui.toggle()
    ui.message(state(seconds=592))
    ui.toggle()
    assert ui.draft() == draft
    ui.message(state(seconds=590))
    assert ui.draft() == draft
    ui.toggle()
    ui.message(state(sid=13))
    assert not ui.mini and not ui.draft() and not ui.saved_draft
    ui.open_form(kind)
    assert ui.reason.get() == ""


def test_history_is_bounded_and_isolated(online):
    ui = online
    ui.message(state())
    for n in range(12):
        ui.message({"type": "show_message", "title": f"Mesaj {n}", "body": "Test"})
        ui.notice.withdraw()
    assert len(ui.announcement_log) == 10
    assert ui.announcement_log[0][1] == "Mesaj 2"
    ui.history()
    ui.notice.withdraw()
    ui.message(state(status="paused"))
    assert ui.announcement_log and not ui.notice.winfo_exists()
    ui.message(state(sid=13))
    assert not ui.announcement_log
    ui.message({"type": "show_message", "body": "Gün sonu"})
    ui.notice.withdraw()
    ui.message({"type": "session_end"})
    assert not ui.announcement_log and not ui.notice.winfo_exists()


def test_reconfigure_after_denial(root):
    client = Client("PC-02", "ws://localhost", "test")
    client.emit("denied", "Erişim reddedildi.")
    window = Window(root, "PC-02", client)
    assert window.denied and window.submit["state"] == "disabled"
    window.reconfigure()
    assert window.retry_setup and client.stopped.is_set()
    window.leave()
    setup = Setup(root, "PC-02", "ws://localhost")
    assert not setup.secret.get()
    setup.demo()
    assert setup.result == ("PC-02", None, None)


def test_setup_cancel_can_retry_without_previous_key(root, monkeypatch):
    monkeypatch.setattr(Client, "run", lambda self: self.stopped.wait(2))
    setup = Setup(root, "PC-01", "ws://localhost")
    setup.secret.insert(0, "first")
    setup.connect()
    first = setup.client
    setup.abort_connection()
    assert first.stopped.is_set() and not setup.secret.get()
    assert setup.go["state"] == "normal"
    setup.secret.insert(0, "second")
    setup.connect()
    assert setup.client is not first
    setup.cancel()


def test_time_bar_after_pause_and_extension(online, monkeypatch):
    ui = online
    now = time.monotonic()
    monkeypatch.setattr(time, "monotonic", lambda: now)
    ui.message(state(seconds=600))
    now += 300
    ui.update_clock(now)
    assert ui.progress.ratio == 0.5
    ui.message(state(seconds=300, status="paused"))
    now += 120
    ui.message(state(seconds=300))
    assert ui.progress.ratio == 0.5
    ui.message(state(seconds=900))
    assert ui.progress.ratio == 0.75
    ui.message(state(sid=13, unlimited=True, seconds=0))
    assert ui.progress is None


@pytest.mark.parametrize("width,height", [(800, 600), (1024, 768), (1366, 768)])
def test_login_fits_screen(root, monkeypatch, width, height):
    monkeypatch.setattr(root, "winfo_screenwidth", lambda: width)
    monkeypatch.setattr(root, "winfo_screenheight", lambda: height)
    ui = Window(root, "PC-01", None)
    root.update_idletasks()
    assert ui.panel.winfo_reqwidth() < width
    assert root.winfo_reqheight() <= height
