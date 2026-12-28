from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.auth import reset_login_rate_limits
from app.config import AGENT_SECRET
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    reset_login_rate_limits()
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
    # Register student with password before requesting session
    r_st = client.post(
        "/api/students",
        json={"student_no": "696", "full_name": "Hasan Hüseyin Varol", "class_name": "9-A", "password": "test1234"},
        headers=duty_hdr,
    )
    assert r_st.status_code == 200

    with client.websocket_connect(f"/ws/agent/PC-03?token={AGENT_SECRET}") as ws:
        # Initial state push (must never leak plaintext emergency_pin, sends hash instead)
        init_msg = ws.receive_json()
        assert init_msg["type"] == "session_state"
        assert init_msg["status"] == "locked"
        assert "emergency_pin" not in init_msg
        assert init_msg.get("emergency_pin_hash", "").startswith("pbkdf2_sha256$")
        assert "usb_write_until" in init_msg

        ws.send_json({"type": "register", "hostname": "PC-03", "mac": "AA:BB:CC:DD:EE:03", "os": "Windows 11 Pro"})
        assert ws.receive_json()["type"] == "session_state"

        # Student requests session from lock screen with valid password
        ws.send_json({"type": "session_request", "student_no": "696", "password": "test1234", "requested_minutes": 40})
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


def test_security_fixes_pin_leak_rate_limit_and_timer(client: TestClient):
    admin_hdr = _login(client, "ogretmen", "aksu2026")
    duty_hdr = _login(client, "nobetci", "nobetci2026")

    # Duty operator must never receive emergency_pin or emergency_pin_hash
    duty_settings = client.get("/api/settings", headers=duty_hdr).json()["settings"]
    assert "emergency_pin" not in duty_settings
    assert "emergency_pin_hash" not in duty_settings

    # Admin operator can still view emergency_pin
    admin_settings = client.get("/api/settings", headers=admin_hdr).json()["settings"]
    assert admin_settings.get("emergency_pin") == "2026"
    assert "emergency_pin_hash" not in admin_settings

    # Timer tick must decrement by exact elapsed_seconds (not always 1)
    client.post(
        "/api/pcs/PC-05/session/start",
        json={"student_no": "701", "student_name": "Test Ogrenci", "class_name": "11-A", "duration_minutes": 10},
        headers=duty_hdr,
    )
    client.app.state.db.tick_active_sessions(elapsed_seconds=3)
    pc5 = client.app.state.db.get_pc("PC-05")
    assert pc5["session"]["remaining_seconds"] == 597

    # Operator login brute-force rate limit (5 fails -> 429)
    for _ in range(5):
        r = client.post("/api/auth/login", json={"username": "ogretmen", "password": "wrong"})
        assert r.status_code == 401
    r_locked = client.post("/api/auth/login", json={"username": "ogretmen", "password": "aksu2026"})
    assert r_locked.status_code == 429
    reset_login_rate_limits()


def test_tamper_evidence_and_help_request(client: TestClient):
    duty_hdr = _login(client, "nobetci", "nobetci2026")
    with client.websocket_connect(f"/ws/agent/PC-06?token={AGENT_SECRET}") as ws:
        init_msg = ws.receive_json()
        assert "bell_schedule" in init_msg
        assert "school_news" in init_msg
        assert "vault_quota_bytes" in init_msg

        ws.send_json({
            "type": "tamper_alert",
            "event": "clock_tamper",
            "detail": "Sistem saati geri alındı",
            "student_name": "Ali Test",
            "evidence_b64": "/9j/4AAQSkZJRgABAQAAAQABAAD/",
        })
        ws.send_json({
            "type": "help_request",
            "category": "Klavye/Fare",
            "detail": "Fare çalışmıyor",
            "student_name": "Ali Test",
        })
        ws.send_json({"type": "register", "hostname": "PC-06", "mac": "AA:BB:CC:DD:EE:06", "os": "Windows 11"})
        ws.receive_json()  # wait for server to finish processing queued WS messages
        notifs = client.get("/api/notifications?status=pending", headers=duty_hdr).json()["notifications"]
        by_type = {n["type"]: n for n in notifs}
        assert "tamper_alert" in by_type
        assert by_type["tamper_alert"]["payload"].get("evidence_b64") == "/9j/4AAQSkZJRgABAQAAAQABAAD/"
        assert "help_request" in by_type
        assert "Klavye/Fare" in by_type["help_request"]["title"]


def test_duty_guest_isolation_and_setup_code_flow(client: TestClient):
    admin_hdr = _login(client, "ogretmen", "aksu2026")
    duty_hdr = _login(client, "nobetci", "nobetci2026")

    # 1. Create a passworded student and a passwordless student
    r1 = client.post(
        "/api/students",
        headers=admin_hdr,
        json={"student_no": "901", "full_name": "Şifreli Öğrenci", "class_name": "10-A", "password": "secret123"},
    )
    assert r1.status_code == 200
    r2 = client.post(
        "/api/students",
        headers=admin_hdr,
        json={"student_no": "902", "full_name": "Yeni Öğrenci", "class_name": "9-B"},
    )
    assert r2.status_code == 200

    # 2. Duty MUST be blocked (403) from manually starting a session for passworded student 901
    blocked = client.post(
        "/api/pcs/PC-07/session/start",
        headers=duty_hdr,
        json={"student_no": "901", "student_name": "Şifreli Öğrenci", "class_name": "10-A", "duration_minutes": 40},
    )
    assert blocked.status_code == 403

    # 3. Duty CAN start a guest session for passwordless student 902, capped at 40m & non-unlimited
    guest = client.post(
        "/api/pcs/PC-07/session/start",
        headers=duty_hdr,
        json={
            "student_no": "902",
            "student_name": "Yeni Öğrenci",
            "class_name": "9-B",
            "duration_minutes": 120,
            "unlimited": True,
            "notes": "Yeni kayıt hazırlık sınıfı",
        },
    )
    assert guest.status_code == 200
    sess = guest.json()["session"]
    assert sess["auth_method"] == "duty_guest"
    assert not sess["unlimited"]
    assert sess["remaining_seconds"] == 40 * 60

    # 4. Profile Vault MUST reject manifest/download (403) for duty_guest session
    vault_resp = client.get(
        f"/api/vault/manifest?pc_id=PC-07&session_id={sess['id']}",
        headers={"Authorization": f"Bearer {AGENT_SECRET}"},
    )
    assert vault_resp.status_code == 403

    # End guest session so student 902 has a previous ended session
    client.post("/api/pcs/PC-07/session/end", headers=duty_hdr, json={"close_apps": True})

    # 5. Duty issues a 6-digit one-time setup code for student 902
    code_resp = client.post("/api/students/902/setup-code", headers=duty_hdr)
    assert code_resp.status_code == 200
    code = code_resp.json()["setup_code"]
    assert len(code) == 6 and code.isdigit()

    # 6. Student redeems the code via Lock Screen WebSocket (setup_password)
    with client.websocket_connect(f"/ws/agent/PC-07?token={AGENT_SECRET}") as ws:
        ws.receive_json()  # initial session_state
        ws.send_json({
            "type": "setup_password",
            "student_no": "902",
            "setup_code": code,
            "new_password": "benimsifrem",
            "request_id": "pw-1",
        })
        res1 = ws.receive_json()
        assert res1["type"] == "request_result"
        assert res1["request_type"] == "setup_password"
        assert res1["decision"] == "approved"

        # Reusing the same one-time code must fail
        ws.send_json({
            "type": "setup_password",
            "student_no": "902",
            "setup_code": code,
            "new_password": "baskasifre",
            "request_id": "pw-2",
        })
        res2 = ws.receive_json()
        assert res2["decision"] == "rejected"

        # Now student 902 has a password, so duty manual start is blocked too
        blocked_after = client.post(
            "/api/pcs/PC-07/session/start",
            headers=duty_hdr,
            json={"student_no": "902", "student_name": "Yeni Öğrenci", "class_name": "9-B", "duration_minutes": 40},
        )
        assert blocked_after.status_code == 403


def test_daily_mandatory_duty_training_flow(client: TestClient):
    admin_hdr = _login(client, "ogretmen", "aksu2026")
    duty_hdr = _login(client, "nobetci", "nobetci2026")

    # Admin is never blocked by daily mandatory training
    st_admin = client.get("/api/training/status", headers=admin_hdr).json()
    assert st_admin["required"] is False

    # Duty operator MUST complete daily training on first login of the day
    st_duty_before = client.get("/api/training/status", headers=duty_hdr).json()
    assert st_duty_before["required"] is True
    assert st_duty_before["completed_today"] is False

    # Completing training marks today complete and writes an audit log
    done = client.post("/api/training/complete", headers=duty_hdr)
    assert done.status_code == 200
    assert done.json()["required"] is False
    assert done.json()["completed_today"] is True

    st_duty_after = client.get("/api/training/status", headers=duty_hdr).json()
    assert st_duty_after["required"] is False
    assert st_duty_after["completed_today"] is True


def test_maintenance_ban_handover_waitlist_and_hardware_unplug(client: TestClient):
    admin_hdr = _login(client, "ogretmen", "aksu2026")
    duty_hdr = _login(client, "nobetci", "nobetci2026")

    # 1. PC Maintenance mode blocks session start
    m1 = client.post("/api/pcs/PC-08/maintenance", headers=duty_hdr, json={"maintenance": True, "note": "Fare bozuk"})
    assert m1.status_code == 200
    assert m1.json()["pc"]["maintenance"] == 1
    blocked = client.post(
        "/api/pcs/PC-08/session/start",
        headers=admin_hdr,
        json={"student_name": "Deneme", "duration_minutes": 40},
    )
    assert blocked.status_code == 400
    m2 = client.post("/api/pcs/PC-08/maintenance", headers=duty_hdr, json={"maintenance": False, "note": ""})
    assert m2.status_code == 200 and m2.json()["pc"]["maintenance"] == 0

    # 2. Student 3-strike auto-ban & admin-only unban
    client.post("/api/students", headers=admin_hdr, json={"student_no": "950", "full_name": "Yaramaz Öğrenci", "class_name": "10-C", "password": "pass1234"})
    client.post("/api/pcs/PC-08/session/start", headers=admin_hdr, json={"student_no": "950", "student_name": "Yaramaz Öğrenci", "class_name": "10-C", "duration_minutes": 40})
    with client.websocket_connect(f"/ws/agent/PC-08?token={AGENT_SECRET}") as ws:
        ws.receive_json()
        for i in range(3):
            ws.send_json({"type": "tamper_alert", "event": "tamper_tool", "detail": f"Deneme {i+1}"})
        ws.send_json({"type": "hardware_unplug", "detail": "USB fare söküldü"})
        ws.send_json({"type": "register", "hostname": "PC-08", "mac": "AA:BB:CC:DD:EE:08", "os": "Windows 11"})
        ws.receive_json()

    # Duty cannot unban (403)
    assert client.delete("/api/students/950/ban", headers=duty_hdr).status_code == 403
    # Banned student cannot start session (403)
    client.post("/api/pcs/PC-08/session/end", headers=admin_hdr, json={"close_apps": True})
    assert client.post("/api/pcs/PC-08/session/start", headers=admin_hdr, json={"student_no": "950", "student_name": "Yaramaz Öğrenci", "duration_minutes": 40}).status_code == 403
    # Admin unbans student
    assert client.delete("/api/students/950/ban", headers=admin_hdr).status_code == 200

    # 3. Handover checklist
    ho = client.post("/api/handover", headers=duty_hdr, json={"peripherals_ok": True, "maintenance_marked": True, "cleanup_done": True, "notes": "Her şey tam"})
    assert ho.status_code == 200
    assert len(client.get("/api/handover", headers=admin_hdr).json()["checklists"]) >= 1

    # 4. Waitlist queue
    w = client.post("/api/waitlist", headers=duty_hdr, json={"student_no": "951", "student_name": "Sıradaki Öğrenci", "class_name": "9-A", "requested_minutes": 40})
    assert w.status_code == 200
    wid = w.json()["entry"]["id"]
    assert client.delete(f"/api/waitlist/{wid}", headers=duty_hdr).status_code == 200


def test_break_glass_recovery_and_token_revocation(client: TestClient, monkeypatch):
    # 1. Existing admin logs in (simulating a stolen token)
    stolen_hdr = _login(client, "ogretmen", "aksu2026")
    assert client.get("/api/auth/me", headers=stolen_hdr).status_code == 200

    # 2. Configure env-based Break-Glass recovery admin
    from app.auth import hash_password
    monkeypatch.setenv("AKSU_RECOVERY_USER", "kurtarma")
    monkeypatch.setenv("AKSU_RECOVERY_PASS_HASH", hash_password("SuperKurtarma2026!"))

    # Recovery admin logs in transparently
    rec_hdr = _login(client, "kurtarma", "SuperKurtarma2026!")
    ops = client.get("/api/operators", headers=rec_hdr).json()["operators"]
    ogretmen_id = next(o["id"] for o in ops if o["username"] == "ogretmen")

    # 3. Recovery admin resets ogretmen password -> bumps token_version
    reset_resp = client.post(
        f"/api/operators/{ogretmen_id}/password",
        headers=rec_hdr,
        json={"password": "YeniGuvenliSifre2026"},
    )
    assert reset_resp.status_code == 200

    # 4. Old stolen token MUST immediately fail with 401
    assert client.get("/api/auth/me", headers=stolen_hdr).status_code == 401

    # 5. New password works cleanly
    new_hdr = _login(client, "ogretmen", "YeniGuvenliSifre2026")
    assert client.get("/api/auth/me", headers=new_hdr).status_code == 200




