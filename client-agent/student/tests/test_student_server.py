"""Optional integration with the sibling FastAPI project, using a disposable DB."""

import os
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path
from threading import Thread

import pytest

from student.session import Session
from student.setup_ui import Setup
from student.ws_client import Client, endpoint

httpx = pytest.importorskip("httpx")
pytest.importorskip("uvicorn")


@pytest.fixture
def backend(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    secret = secrets.token_urlsafe(24)
    env = dict(
        os.environ,
        AKSU_DATA_DIR=str(tmp_path),
        AKSU_DB_PATH=str(tmp_path / "test.db"),
        AKSU_AGENT_SECRET=secret,
        AKSU_DISCOVERY_PORT="0",
        PYTHONDONTWRITEBYTECODE="1",
    )
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=Path(__file__).resolve().parents[3] / "server",
        env=env,
    )
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}/api/", trust_env=False
        ) as api:
            for _ in range(100):
                assert proc.poll() is None, "FastAPI exited before startup"
                try:
                    login = api.post(
                        "auth/login",
                        json={"username": "nobetci", "password": "nobetci2026"},
                    )
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                pytest.fail("FastAPI startup timed out")
            api.headers["Authorization"] = (
                "Bearer " + login.raise_for_status().json()["token"]
            )
            yield api, endpoint(f"ws://127.0.0.1:{port}", "PC-01"), secret
    finally:
        proc.terminate()
        proc.wait(timeout=5)


def test_setup_connects_with_real_backend(backend, root):
    _, url, secret = backend
    setup = Setup(root, "PC-01", url.split("/ws/")[0])
    try:
        setup.secret.insert(0, secret)
        setup.connect()
        assert not setup.secret.get()
        timer = root.after(6000, setup.cancel)
        root.wait_window(setup)
        root.after_cancel(timer)
        assert setup.result
        pc, client, outbox = setup.result
        assert pc == "PC-01" and outbox.empty()
        assert client.events.get(timeout=2)[1]["status"] == "locked"
    finally:
        if setup.client:
            setup.client.stopped.set()


def test_denied_stops_retrying(backend):
    _, url, _ = backend
    client = Client("PC-01", url, "invalid-test-value")
    thread = Thread(target=client.run, daemon=True)
    thread.start()
    try:
        event, reason = client.events.get(timeout=5)
        assert event == "denied" and "invalid-test-value" not in reason
        thread.join(2)
        assert not thread.is_alive()
    finally:
        client.stopped.set()


@pytest.fixture
def live_student(backend):
    api, url, secret = backend
    client = Client("PC-01", url, secret)
    thread = Thread(target=client.run, daemon=True)
    thread.start()
    s = Session()

    def receive(expected):
        event, data = client.events.get(timeout=5)
        assert event == expected
        if event == "message":
            s.apply(data, time.monotonic())
            client.locked = s.status != "active"
        return data

    def submit(request):
        s.track(request, time.monotonic())
        outbox.put(request)
        assert receive("sent") == request["type"]
        for _ in range(50):
            notes = (
                api.get("notifications?status=pending")
                .raise_for_status()
                .json()["notifications"]
            )
            if notes:
                break
            time.sleep(0.05)
        assert notes and notes[0]["type"] == request["type"]
        if s.session_id is not None:
            assert notes[0]["payload"]["session_id"] == s.session_id
        return notes[0]["id"]

    try:
        outbox = receive("online")
        receive("message")
        receive("message")  # server sends another snapshot after register
        assert s.status == "locked" and s.rules
        yield api, s, receive, submit
    finally:
        client.stopped.set()
        thread.join(3)


def test_approval_lifecycle(live_student):
    api, s, receive, submit = live_student

    def resolve(request, decision="approved"):
        note_id = submit(request)
        api.post(
            f"notifications/{note_id}/resolve",
            json={"decision": decision, "duration_minutes": 15},
        ).raise_for_status()
        response = receive("message")
        assert request["type"] not in s.pending
        return response

    request = s.request("session_request", student_no="0001")
    result = resolve(request, "rejected")
    assert result["request_id"] == request["request_id"]
    assert result["decision"] == "rejected" and s.status == "locked"
    resolve(s.request("session_request", student_no="0001", minutes=10))
    assert s.status == "active" and 590 <= s.seconds <= 600
    resolve(s.request("extend_request", reason="Deneme", minutes=40))
    assert 2980 <= s.seconds <= 3000
    resolve(s.request("usb_write_request", reason="Deneme", drive="E:"))
    assert s.usb_approved
    for expected in ("paused", "active"):
        api.post("pcs/PC-01/session/pause").raise_for_status()
        receive("message")
        assert s.status == expected
        assert 860 < s.usb_until - time.monotonic() <= 900
    api.post("pcs/PC-01/session/end", json={"close_apps": False}).raise_for_status()
    receive("message")
    assert s.status == "locked" and not s.usb_approved


@pytest.mark.parametrize("kind", ["extend_request", "usb_write_request"])
def test_old_request_rejected_after_student_change(live_student, kind):
    api, session, receive, submit = live_student

    def start(number):
        api.post(
            "pcs/PC-01/session/start",
            json={
                "student_no": number,
                "student_name": f"Test {number}",
                "duration_minutes": 10,
            },
        ).raise_for_status()
        snapshot = receive("message")
        assert snapshot["student_no"] == number and session.status == "active"
        return session.session_id

    first = start("0001")
    note_id = submit(session.request(kind, reason="Test", drive="E:"))
    api.post("pcs/PC-01/session/end", json={"close_apps": False}).raise_for_status()
    assert receive("message")["type"] == "session_end"
    second = start("0002")
    assert second != first
    before = session.seconds

    response = api.post(
        f"notifications/{note_id}/resolve", json={"decision": "approved"}
    )
    assert response.status_code == 409
    rejected = (
        api.get("notifications?status=rejected")
        .raise_for_status()
        .json()["notifications"]
    )
    assert any(
        note["id"] == note_id and note["status"] == "rejected" for note in rejected
    )
    pcs = api.get("pcs").raise_for_status().json()["pcs"]
    pc = next(item for item in pcs if item["pc_id"] == "PC-01")
    assert pc["session"]["id"] == second
    assert 0 < pc["session"]["remaining_seconds"] <= before
    assert not pc["usb_write_enabled"] and pc["usb_write_until"] is None
