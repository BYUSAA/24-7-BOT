from pathlib import Path

from bot24.database import Database


def test_database_persists_heartbeat_and_events(tmp_path: Path) -> None:
    database = Database(tmp_path / "nested" / "bot.db")
    database.initialize()
    database.record_heartbeat()
    database.add_event("info", "test event")

    state = database.get_state()
    assert state["status"] == "running"
    assert state["cycle_count"] == 1
    assert state["heartbeat_at"] is not None
    assert database.list_events(10)[0]["message"] == "test event"
    assert database.check() is True


def test_event_limit_is_bounded(tmp_path: Path) -> None:
    database = Database(tmp_path / "bot.db")
    database.initialize()
    for number in range(5):
        database.add_event("INFO", f"event {number}")

    assert len(database.list_events(2)) == 2
    assert len(database.list_events(0)) == 1
    assert len(database.list_events(1000)) == 5
