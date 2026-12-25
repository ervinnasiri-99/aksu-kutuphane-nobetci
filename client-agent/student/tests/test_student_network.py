import json
import queue
import socket
from threading import Thread

import pytest
from websockets.sync.server import serve

from student import ws_client
from student.ws_client import Client, discover, endpoint


@pytest.mark.parametrize("kind", ["extend_request", "usb_write_request"])
def test_request_bound_to_active_session(kind):
    request = {"type": kind, "session_id": 7}
    assert ws_client.current_request(request, "active", 7)
    assert not ws_client.current_request(request, "active", 8)
    assert not ws_client.current_request(request, "paused", 7)
    assert not ws_client.current_request(request, "locked", None)


def test_address():
    assert endpoint("wss://example.org/", "PC-01") == "wss://example.org/ws/agent/PC-01"
    for address in (
        "ws://example.org",
        "wss://user@host",
        "https://host",
        "wss://host/path",
    ):
        with pytest.raises(ValueError):
            endpoint(address, "PC-01")


@pytest.mark.parametrize("token", [None, "", " ", "abc\r\nTest: x", "öğrenci"])
def test_invalid_token(token):
    with pytest.raises(ValueError):
        Client("PC-01", endpoint("ws://localhost", "PC-01"), token)


def test_discover():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(2)

        def reply():
            raw, addr = sock.recvfrom(1024)
            assert json.loads(raw)["type"] == "AKSU_DISCOVER"
            sock.sendto(b"[]", addr)
            sock.sendto(b"not json", addr)
            for port in (0, 8080, 8080):
                packet = {
                    "type": "AKSU_SERVER_HERE",
                    "ws_path": ws_client.PATH,
                    "http_port": port,
                }
                sock.sendto(json.dumps(packet).encode(), addr)

        worker = Thread(target=reply)
        worker.start()
        assert discover("PC-01", sock.getsockname(), 0.4) == ["ws://127.0.0.1:8080"]
        worker.join()


def test_websocket_reconnect(monkeypatch):
    monkeypatch.setattr(ws_client, "HEARTBEAT", 0.25)
    packets = queue.Queue()

    def handle(ws):
        assert ws.request.headers["Authorization"] == "Bearer key"
        packets.put((ws.request.path, json.loads(ws.recv(timeout=3))))
        ws.send("bad json")
        ws.send('{"type":"session_state","status":"locked"}')
        ws.send('{"type":"cleanup_trigger","cmd_id":"demo"}')
        for _ in range(4):
            packets.put(json.loads(ws.recv(timeout=4)))

    with serve(handle, "127.0.0.1", 0) as server:
        port = server.socket.getsockname()[1]
        client = Client("PC-02", endpoint(f"ws://127.0.0.1:{port}", "PC-02"), "key")
        Thread(target=server.serve_forever, daemon=True).start()
        thread = Thread(target=client.run, daemon=True)
        thread.start()
        try:
            path, hello = packets.get(timeout=4)
            assert path == "/ws/agent/PC-02" and hello["type"] == "register"
            event, outbox = client.events.get(timeout=3)
            assert event == "online"
            outbox.put({"type": "session_request", "student_no": "001"})
            assert client.events.get(timeout=3)[1]["status"] == "locked"
            messages = [packets.get(timeout=4) for _ in range(4)]
            assert all(m["pc_id"] == "PC-02" for m in messages)
            assert sorted(m["type"] for m in messages) == [
                "cmd_result",
                "heartbeat",
                "heartbeat",
                "session_request",
            ]
            assert not next(m["ok"] for m in messages if m["type"] == "cmd_result")
            assert client.events.get(timeout=3)[0] == "sent"
            assert client.events.get(timeout=3)[0] == "offline"
            outbox.put({"type": "session_request", "student_no": "OLD"})
            assert packets.get(timeout=4)[1]["type"] == "register"
            assert client.events.get(timeout=3)[1] is not outbox
            assert all(
                packets.get(timeout=3)["type"] != "session_request" for _ in range(4)
            )
        finally:
            client.stopped.set()
            server.shutdown()
            thread.join(3)
        assert not thread.is_alive()
