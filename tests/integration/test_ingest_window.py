from datetime import UTC, datetime, timedelta

from data.dataset import raw_events, redate_events
from tests.unit.test_loader_determinism import fixture_rows


def test_redated_events_inside_accepted_window_and_preserve_order_and_hour():
    rows = fixture_rows(20)
    now = datetime.now(UTC).replace(microsecond=0)
    raw = raw_events(rows, window_days=3)
    redated = redate_events(rows, window_days=3, now=now)
    assert len(raw) == len(redated)
    assert all(now - timedelta(days=10) <= event.timestamp <= now + timedelta(days=1) for event in redated)

    by_identity = {}
    for event in redated:
        by_identity.setdefault(event.identifier, []).append(event)
    for events in by_identity.values():
        ordered = sorted(events, key=lambda event: event.timestamp)
        kinds = [event.event for event in ordered]
        assert kinds[0] == "$flag_exposure"
        if "visit" in kinds:
            assert ordered[kinds.index("visit")].timestamp > ordered[0].timestamp
        if "purchase" in kinds:
            assert ordered[kinds.index("purchase")].timestamp > ordered[0].timestamp

    for before, after in zip(raw, redated, strict=True):
        assert before.identifier == after.identifier
        assert before.event == after.event
        assert before.timestamp.hour == after.timestamp.hour
        assert before.timestamp.minute == after.timestamp.minute
