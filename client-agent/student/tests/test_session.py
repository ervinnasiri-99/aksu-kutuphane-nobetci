from datetime import UTC, datetime, timedelta, timezone

import pytest

from student.session import Session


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


def test_rejection_must_match_latest_request_and_type():
    s = Session()
    first = s.request("session_request", student_no="01")
    s.track(first, 0)
    s.apply({"type": "session_state", "status": "locked"}, 1)
    second = s.request("session_request", student_no="02")
    with pytest.raises(ValueError):
        s.track(second, 15)
    s.track(second, 31)
    result = {
        "type": "request_result",
        "request_type": "session_request",
        "decision": "rejected",
        "reason": "Salon dolu.",
        "request_id": first["request_id"],
    }
    assert not s.apply(result, 32)
    result["request_id"] = second["request_id"]
    assert not s.apply({**result, "request_type": "extend_request"}, 32)
    assert "Salon dolu" in s.apply(result, 33)
    assert not s.apply(result, 34)
    s.track(s.request("session_request", student_no="03"), 35)
    s.apply({"type": "session_end"}, 36)
    assert not s.pending


@pytest.mark.parametrize("zone", [None, UTC, timezone(timedelta(hours=3))])
def test_usb_snapshot_clock(zone):
    s = Session()
    end = datetime.now(zone) + timedelta(seconds=90)
    s.apply(active(usb_write_enabled=True, usb_write_until=end.isoformat()), 5)
    assert s.usb_clock(5) == "USB  01:30"
    s.tick(96)
    assert not s.usb_approved and not s.usb_clock(96)


@pytest.mark.parametrize("until", ["bad", 30, "2001-01-01T00:00:00"])
def test_invalid_or_old_approval(until):
    s = Session()
    s.apply(active(usb_write_enabled=True, usb_write_until=until), 10)
    assert not s.usb_approved
