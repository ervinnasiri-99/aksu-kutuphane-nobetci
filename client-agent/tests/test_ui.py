import tkinter as tk

import pytest

from agent.kiosk_ui import Window


def test_demo_windows():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk display unavailable")
    root.withdraw()
    try:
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
    finally:
        root.destroy()
