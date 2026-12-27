"""The activity log's hash chain."""

import pytest

from network.database import transaction


@pytest.fixture
def busy_log(http, join, new_job):
    """A log with a few different events in it."""
    join("Researcher-1", "research")
    join("Wríter ✓")
    new_job()
    events = http.get("/events").json()["events"]
    assert len(events) >= 5
    return events


def test_the_chain_links_every_event(http, busy_log):
    assert busy_log[0]["prev_hash"] == "0" * 64
    for before, after in zip(busy_log, busy_log[1:]):
        assert after["prev_hash"] == before["hash"]
    reply = http.get("/events/verify").json()
    assert reply == {"ok": True, "checked": len(busy_log), "first_bad_seq": None}


@pytest.mark.parametrize("change, first_bad", [
    ("UPDATE events SET why = 'Nothing to see' WHERE seq = 3", 3),
    ("UPDATE events SET data = '{\"trust_after\": 100}' WHERE seq = 2", 2),
    ("UPDATE events SET time_ms = time_ms + 1 WHERE seq = 1", 1),
    ("DELETE FROM events WHERE seq = 3", 4),
    ("DELETE FROM events WHERE seq = 1", 2),
])
def test_changing_an_old_event_is_noticed(settings, http, busy_log, change, first_bad):
    with transaction(settings.database) as db:
        db.execute(change)
    reply = http.get("/events/verify").json()
    assert (reply["ok"], reply["first_bad_seq"]) == (False, first_bad)


def test_an_empty_log_is_fine(http):
    assert http.get("/events/verify").json()["ok"] is True
