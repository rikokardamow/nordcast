import hashlib
import importlib.util
import json
import sys
from datetime import timedelta
from pathlib import Path

from test_freeze_and_score import NOW, live  # noqa: F401 - the fixture

from nordcast import freeze

sys.path.insert(0, str(Path(__file__).parent.parent / "jobs"))
spec = importlib.util.spec_from_file_location(
    "stamp_daily", Path(__file__).parent.parent / "jobs" / "stamp_daily.py"
)
stamp_daily = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stamp_daily)


def test_a_finished_day_is_written_once_with_its_hash(live, tmp_path, monkeypatch):  # noqa: F811
    db, release = live
    rows = freeze.freeze_rows(db, release, 15, NOW)
    monkeypatch.setattr(stamp_daily, "FROZEN", tmp_path)
    monkeypatch.setattr(stamp_daily.stamp, "stamp", lambda path: None)  # no calendars
    today = stamp_daily.today_copenhagen(NOW)
    assert stamp_daily.unstamped_days(db, today) == []  # today isn't finished
    (day,) = stamp_daily.unstamped_days(db, today + timedelta(days=1))
    path, sha = stamp_daily.write_day(db, day)
    written = json.loads(path.read_text())
    assert [r["sha256"] for r in written] == [r["sha256"] for r in rows]
    assert sha.read_text().split()[0] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert stamp_daily.unstamped_days(db, today + timedelta(days=1)) == []


def test_a_missing_proof_is_retried(tmp_path):
    day = tmp_path / "dk1-2026-11-02.json"
    day.write_text("[]\n")
    Path(f"{day}.sha256").write_text("x  dk1-2026-11-02.json\n")
    # the calendars are down: nothing is made, and the file is left alone
    assert stamp_daily.restamp_missing(tmp_path, lambda p: None) == []
    assert day.read_text() == "[]\n"

    def fake(path):
        proof = Path(f"{path}.ots")
        proof.write_bytes(b"proof")
        return proof

    assert stamp_daily.restamp_missing(tmp_path, fake) == [tmp_path / f"{day.name}.ots"]
    # the proof exists now, so a third call has nothing to do; a day that
    # already has one is never re-stamped
    assert stamp_daily.restamp_missing(tmp_path, fake) == []
    assert day.read_text() == "[]\n"


def test_restamp_missing_ignores_everything_but_the_day_files(tmp_path):
    (tmp_path / "dk1-2026-11-02.json.sha256").write_text("x\n")
    (tmp_path / "notes.json").write_text("[]\n")
    calls = []
    assert stamp_daily.restamp_missing(tmp_path, lambda p: calls.append(p)) == []
    assert calls == []
    assert stamp_daily.restamp_missing(tmp_path / "missing", lambda p: 1 / 0) == []
