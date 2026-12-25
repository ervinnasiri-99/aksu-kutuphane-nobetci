import queue

from student.kiosk_ui import Window
from student.setup_ui import Setup
from student.ws_client import Client


def test_demo_windows(root):
    ui = Window(root, "PC-01", None)
    ui.number.insert(0, "ABC")
    ui.login()
    assert "rakam" in ui.feedback.get()
    ui.demo({"type": "session_request", "requested_minutes": 40})
    assert ui.session.status == "active"
    ui.toggle()
    assert ui.mini
    ui.toggle()
    ui.open_form("extend_request")
    ui.demo({"type": "extend_request", "requested_minutes": 10})
    assert 2998 <= ui.session.seconds <= 3000
    ui.open_form("usb_write_request")
    ui.demo({"type": "usb_write_request"})
    assert ui.session.usb_approved
    ui.message(
        {
            "type": "session_state",
            "status": "paused",
            "session_id": 1,
            "remaining_seconds": 200,
        }
    )
    assert ui.session.status == "paused"
    ui.message({"type": "session_end"})
    assert ui.number.get() == ""


def test_setup_requires_confirmation(root):
    setup = Setup(root, "PC-03")
    setup.scans.put(["ws://192.0.2.1:8080"])
    setup.scan_result()
    assert not setup.address.get()
    setup.address.current(0)
    setup.secret.insert(0, "test-value")
    setup.connect()
    assert not setup.client and "wss://" in setup.feedback.get()
    setup.demo()
    assert setup.result == ("PC-03", None, None)


def test_rejection_visible_while_minimized(root):
    client = Client("PC-03", "ws://localhost", "test")
    outbox = queue.Queue()
    ui = Window(root, "PC-03", client, outbox)
    ui.message(
        {
            "type": "session_state",
            "status": "active",
            "session_id": 3,
            "remaining_seconds": 300,
        }
    )
    assert ui.send("extend_request", reason="Proje")
    msg = outbox.get_nowait()
    ui.toggle()
    result = {
        "type": "request_result",
        "request_type": "extend_request",
        "request_id": msg["request_id"],
        "decision": "rejected",
        "reason": "Ders bitiyor.",
    }
    ui.message(result)
    assert not ui.mini and "Ders bitiyor" in ui.feedback.get()
    assert ui.send("extend_request", reason="Proje")
    ui.message(result)
    assert "Ders bitiyor" not in ui.feedback.get()
