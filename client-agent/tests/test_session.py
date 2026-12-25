import pytest

from agent.session import Session


def active(**fields):
    return {
        "type": "session_state",
        "status": "active",
        "session_id": 5,
        "student_name": "Örnek",
        "remaining_seconds": 3601,
        **fields,
    }


def test_clock_pause_resume_expiry():
    s = Session()
    s.apply(active(), 10)
    assert s.clock(10.5) == "01:00:01"
    assert s.clock(12) == "00:59:59"
    s.apply(active(status="paused", remaining_seconds=30), 20)
    assert s.clock(900) == "00:00:30"
    s.apply(active(remaining_seconds=30), 900)
    assert not s.tick(929.9)
    assert s.tick(930)
    assert s.status == "locked" and not s.student and s.session_id is None


def test_unlimited_end():
    s = Session()
    s.apply(active(unlimited=True, remaining_seconds=0), 1)
    assert not s.tick(1000) and s.clock(1000) == "Sınırsız"
    with pytest.raises(ValueError):
        s.request("extend_request", reason="Ödev")
    assert s.apply({"type": "session_end", "reason": "Bitti"}, 1001) == "Bitti"
    assert s == Session()


def test_usb_expiry_and_new_session():
    s = Session()
    s.apply(active(), 0)
    grant = {"type": "usb_write_grant", "enabled": True, "duration_minutes": 2}
    s.apply(grant, 0)
    s.tick(119)
    assert s.usb_approved
    s.tick(120)
    assert not s.usb_approved
    s.apply(grant, 121)
    s.apply(active(session_id=6), 122)
    assert not s.usb_approved and s.usb_until is None


@pytest.mark.parametrize("bad", ["", "  ", "12.3", "A", "3" * 13])
def test_invalid_numbers(bad):
    with pytest.raises(ValueError):
        Session().request("session_request", student_no=bad)


def test_student_requests():
    s = Session()
    assert s.request("session_request", student_no=" 001 ")["student_no"] == "001"
    with pytest.raises(ValueError):
        s.request("extend_request", reason="Ödev")
    s.apply(active(), 0)
    with pytest.raises(ValueError):
        s.request("session_request", student_no="123")
    with pytest.raises(ValueError):
        s.request("usb_write_request", drive="z:/x", reason="Sunum")
    assert s.request("usb_write_request", reason=" Sunum ", drive="e:") == {
        "type": "usb_write_request",
        "drive": "E:",
        "reason": "Sunum",
    }
    assert (
        s.request("extend_request", reason="Ödev", minutes=80)["requested_minutes"]
        == 80
    )


@pytest.mark.parametrize("value", [-1, None, "50", [], True])
def test_bad_time_locks(value):
    s = Session()
    s.apply(active(remaining_seconds=value), 10)
    assert s.status == "locked"
