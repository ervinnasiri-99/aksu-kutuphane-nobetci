from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import AGENT_SECRET
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    app = create_app(str(tmp_path / "test.db"))
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_rbac_and_settings(client: TestClient):
    admin_hdr = _login(client, "ogretmen", "aksu2026")
    duty_hdr = _login(client, "nobetci", "nobetci2026")

    # Duty student cannot modify settings or list operators
    assert client.put("/api/settings", json={"emergency_pin": "9999"}, headers=duty_hdr).status_code == 403
    assert client.get("/api/operators", headers=duty_hdr).status_code == 403

    # Admin teacher can modify settings
    res = client.put("/api/settings", json={"emergency_pin": "4321"}, headers=admin_hdr)
    assert res.status_code == 200
    assert res.json()["settings"]["emergency_pin"] == "4321"


def test_session_lifecycle_and_roaming(client: TestClient):
    duty_hdr = _login(client, "nobetci", "nobetci2026")

    # Start 10-min recess session on PC-01
    r = client.post(
        "/api/pcs/PC-01/session/start",
        json={"student_no": "134", "student_name": "İbrahim Hamza Ergenekon", "class_name": "9-A", "duration_minutes": 10},
        headers=duty_hdr,
    )
    assert r.status_code == 200
    assert r.json()["session"]["remaining_seconds"] == 600

    # Extend +40 min
    r = client.post("/api/pcs/PC-01/session/extend", json={"add_minutes": 40}, headers=duty_hdr)
    assert r.status_code == 200
    assert 2995 <= r.json()["session"]["remaining_seconds"] <= 3000

    # Pause & resume
    r = client.post("/api/pcs/PC-01/session/pause", headers=duty_hdr)
    assert r.json()["session"]["status"] == "paused"
    r = client.post("/api/pcs/PC-01/session/pause", headers=duty_hdr)
    assert r.json()["session"]["status"] == "active"

    # Move PC-01 -> PC-02 (Roaming)
    r = client.post("/api/pcs/PC-01/session/move", json={"target_pc_id": "PC-02"}, headers=duty_hdr)
    assert r.status_code == 200
    pcs = {p["pc_id"]: p for p in client.get("/api/pcs", headers=duty_hdr).json()["pcs"]}
    assert pcs["PC-01"]["session"] is None
    assert pcs["PC-02"]["session"]["student_no"] == "134"

    # End session
    assert client.post("/api/pcs/PC-02/session/end", json={"close_apps": True}, headers=duty_hdr).status_code == 200


def test_agent_ws_requests_usb_and_tamper(client: TestClient):
    duty_hdr = _login(client, "nobetci", "nobetci2026")

    with client.websocket_connect(f"/ws/agent/PC-03?token={AGENT_SECRET}") as ws:
        # Initial state push (must never leak emergency_pin, must include usb_write_until)
        init_msg = ws.receive_json()
        assert init_msg["type"] == "session_state"
        assert init_msg["status"] == "locked"
        assert "emergency_pin" not in init_msg
        assert "usb_write_until" in init_msg

        ws.send_json({"type": "register", "hostname": "PC-03", "mac": "AA:BB:CC:DD:EE:03", "os": "Windows 11 Pro"})
        assert ws.receive_json()["type"] == "session_state"

        # Student requests session from lock screen
        ws.send_json({"type": "session_request", "student_no": "696", "student_name": "Hasan Hüseyin Varol", "class_name": "9-A", "requested_minutes": 40})
        notifs = client.get("/api/notifications?status=pending", headers=duty_hdr).json()["notifications"]
        assert len(notifs) == 1
        assert notifs[0]["type"] == "session_request"

        # Duty approves -> agent receives active session_state
        client.post(f"/api/notifications/{notifs[0]['id']}/resolve", json={"decision": "approved", "duration_minutes": 40}, headers=duty_hdr)
        state_msg = ws.receive_json()
        assert state_msg["type"] == "session_state"
        assert state_msg["status"] == "active"
        assert state_msg["student_no"] == "696"

        # Student requests USB write permission
        ws.send_json({"type": "usb_write_request", "drive": "E:", "reason": "Sunum kaydedeceğim"})
        usb_notifs = client.get("/api/notifications?status=pending", headers=duty_hdr).json()["notifications"]
        assert usb_notifs[0]["type"] == "usb_write_request"
        client.post(f"/api/notifications/{usb_notifs[0]['id']}/resolve", json={"decision": "approved", "duration_minutes": 15}, headers=duty_hdr)
        usb_cmd = ws.receive_json()
        assert usb_cmd["type"] == "usb_write_grant"
        assert usb_cmd["enabled"] is True

        # Anti-tamper alert
        ws.send_json({"type": "tamper_alert", "event": "watchdog_restart", "detail": "taskkill tespit edildi", "student_name": "Hasan Hüseyin Varol"})
        pcs = {p["pc_id"]: p for p in client.get("/api/pcs", headers=duty_hdr).json()["pcs"]}
        assert pcs["PC-03"]["tamper_active"] is True

        # Dismiss tamper
        client.post("/api/pcs/PC-03/command", json={"action": "dismiss_tamper"}, headers=duty_hdr)
        dismiss_cmd = ws.receive_json()
        assert dismiss_cmd["type"] == "dismiss_tamper"


def test_reports_csv_and_pdf(client: TestClient):
    admin_hdr = _login(client, "ogretmen", "aksu2026")
    client.post(
        "/api/pcs/PC-04/session/start",
        json={"student_no": "501", "student_name": "Deneme Öğrenci", "class_name": "10-B", "duration_minutes": 40},
        headers=admin_hdr,
    )
    summary = client.get("/api/analytics/summary", headers=admin_hdr).json()
    assert summary["total_sessions"] >= 1

    csv_res = client.get("/api/reports/export?format=csv", headers=admin_hdr)
    assert csv_res.status_code == 200
    assert "Deneme Öğrenci" in csv_res.text

    pdf_res = client.get("/api/reports/export?format=pdf", headers=admin_hdr)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")


def test_real_eokul_xls_import_if_ventoy_mounted(client: TestClient):
    sample = Path("/media/ergenecore/Ventoy/9-A.xls")
    if not sample.exists():
        pytest.skip("Ventoy USB takılı değil")
    admin_hdr = _login(client, "ogretmen", "aksu2026")
    with sample.open("rb") as f:
        res = client.post(
            "/api/students/import",
            files=[("files", ("9-A.xls", f.read(), "application/vnd.ms-excel"))],
            headers=admin_hdr,
        )
    assert res.status_code == 200
    body = res.json()
    assert body["added"] >= 10
    students = client.get("/api/students?q=ERGENEKON", headers=admin_hdr).json()["students"]
    assert any(s["class_name"] == "9-A" for s in students)
