"""The offline record verifier, on the committed frozen files and on synthetic
copies. Nothing here needs the database or a network."""

import csv
import hashlib
import json
import shutil
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from nordcast import freeze, verify

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "forecasts" / "frozen"


def _report(day):
    return verify.FileReport(
        path=Path(f"dk1-{day}.json"),
        day=day,
        rows=0,
        bad_hashes=[],
        late=[],
        after_gate=[],
        file_sha256_ok=True,
        proof="pending",
    )


def test_canonical_hash_matches_make_row():
    gate = datetime(2026, 10, 28, 19, 44, tzinfo=UTC)
    row = freeze.make_row(
        {"kind": "dk1_isp", "scheduled_at": gate},
        gate + timedelta(minutes=1),
        15,
        datetime(2026, 10, 28, 19, 26, 1, 484906, tzinfo=UTC),
        "model",
        "model",
        "frozen",
        {
            "point": 1.0,
            "q10": -205.3,
            "q50": 1.0,
            "q90": 190.0,
            "direction": "none",
            "p_up": 0.0,
            "p_down": 0.0,
            "model_version": "v0-persistence",
        },
    )
    assert verify.canonical_sha256(row) == row["sha256"]
    assert verify.gate(row) == gate


def test_a_real_row_recomputes_by_hand():
    # The first frozen row of the record, worked from the file: the hash is
    # sha256 of its other fields as sorted-key compact JSON.
    first = json.loads((FROZEN / "dk1-2026-10-28.json").read_text())[0]
    assert first["sha256"] == (
        "9c1039f86864da4e68fa12bdca3e8de3c260ad2a3d749a12cf356fe47ef668f2"
    )
    assert verify.canonical_sha256(first) == first["sha256"]


def test_tampered_row_is_caught(tmp_path):
    src = FROZEN / "dk1-2026-10-28.json"
    rows = json.loads(src.read_text())
    i = next(k for k, r in enumerate(rows) if r["point"] is not None)
    rows[i]["point"] = f"{float(rows[i]['point']) + 0.1:.1f}"
    dst = tmp_path / src.name
    dst.write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    for ext in (".sha256", ".ots"):
        shutil.copy(f"{src}{ext}", f"{dst}{ext}")
    r = verify.verify_file(dst)
    assert r.bad_hashes == [i]
    assert r.file_sha256_ok is False
    assert r.proof == "mismatch"
    assert not r.ok


def test_a_missing_proof_and_a_missing_hash_file_are_reported(tmp_path):
    src = FROZEN / "dk1-2026-10-28.json"
    dst = tmp_path / src.name
    shutil.copy(src, dst)
    r = verify.verify_file(dst)
    assert (r.proof, r.file_sha256_ok, r.ok) == ("missing", False, False)


def test_a_row_frozen_after_its_gate_is_late_and_after_gate(tmp_path):
    src = FROZEN / "dk1-2026-10-28.json"
    rows = json.loads(src.read_text())
    gate = verify.gate(rows[0])
    rows[0]["data_cutoff"] = (gate + timedelta(seconds=5)).isoformat()
    rows[0]["sha256"] = verify.canonical_sha256(rows[0])
    dst = tmp_path / src.name
    dst.write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    r = verify.verify_file(dst)
    assert r.bad_hashes == []
    assert r.after_gate == [0]
    assert r.late == [0]  # 15 min ahead was promised; only 55 s remained


def test_the_committed_record_verifies():
    reports = verify.verify_dir(FROZEN)
    assert [r.day for r in reports] == [
        date(2026, 10, 28),
        date(2026, 10, 29),
        date(2026, 10, 30),
    ]
    assert [r.rows for r in reports] == [12, 204, 105]
    assert all(r.bad_hashes == [] for r in reports)
    assert all(r.late == [] and r.after_gate == [] for r in reports)
    assert all(r.file_sha256_ok for r in reports)
    assert all(r.proof == "attested" for r in reports)
    assert all(r.ok for r in reports)
    assert verify.missing_days(reports) == []
    counts = verify.total_counts(reports)
    assert counts[("model", "model", 15)] == 22
    assert counts[("challenger", "lightgbm_v1", 15)] == 19
    assert sum(counts.values()) == 321


def test_a_gap_day_is_listed():
    reports = [_report(date(2026, 10, d)) for d in (28, 30, 31)]
    assert verify.missing_days(reports) == [date(2026, 10, 29)]
    assert verify.missing_days([]) == []
    assert verify.missing_days(reports[:1]) == []


def test_days_since():
    assert verify.days_since(date(2026, 10, 31), date(2026, 11, 21)) == 21


# --- the hourly backups --------------------------------------------------------


def _backup(tmp_path, rows, frozen_at):
    """A minimal nordcast-backups checkout holding `rows` frozen at `frozen_at`."""
    folder = tmp_path / "backups" / "data" / "forecast"
    folder.mkdir(parents=True)
    with open(folder / "2026-10.csv", "w", newline="") as fd:
        w = csv.DictWriter(
            fd, fieldnames=["forecast_id", "frozen_at", "sha256", "payload"]
        )
        w.writeheader()
        for i, (row, t) in enumerate(zip(rows, frozen_at, strict=True), 1):
            w.writerow(
                {
                    "forecast_id": i,
                    "frozen_at": t.strftime("%Y-%m-%d %H:%M:%S.%f+00"),
                    "sha256": row["sha256"],
                    "payload": json.dumps(row),
                }
            )
    return tmp_path / "backups"


def _day28():
    rows = json.loads((FROZEN / "dk1-2026-10-28.json").read_text())
    times = [
        datetime.fromisoformat(r["data_cutoff"]) + timedelta(milliseconds=30)
        for r in rows
    ]
    return rows, times


def test_backup_day_matches_the_stamped_file(tmp_path):
    rows, times = _day28()
    folder = _backup(tmp_path, rows, times)
    (b,) = verify.backup_days(folder, verify.verify_dir(FROZEN))
    assert (b.day, b.rows) == (date(2026, 10, 28), 12)
    assert (b.bad_hashes, b.column_mismatch, b.after_gate, b.late) == (0, 0, 0, 0)
    assert b.has_file and b.file_matches is True


def test_backup_day_without_a_file_is_frozen_but_unstamped(tmp_path):
    rows, times = _day28()
    (b,) = verify.backup_days(_backup(tmp_path, rows, times), [])
    assert b.unstamped and b.file_matches is None
    assert "none: frozen but not stamped" in verify.markdown([], [b])


def test_backup_catches_a_changed_payload_and_a_late_freeze(tmp_path):
    rows, times = _day28()
    rows[1] = {**rows[1], "q50": "999.0"}  # payload changed, sha256 left as it was
    times[2] = verify.gate(rows[2]) + timedelta(seconds=1)
    (b,) = verify.backup_days(_backup(tmp_path, rows, times), verify.verify_dir(FROZEN))
    assert b.bad_hashes == 1
    assert b.after_gate == 1 and b.late == 1
    assert b.file_matches is True  # the sha256 column is what the file is compared on


def test_a_day_is_the_copenhagen_day_of_frozen_at(tmp_path):
    rows, _ = _day28()
    # 23:30 UTC on 28 Oct is 00:30 on 29 Oct in Copenhagen (UTC+1 after 25 Oct).
    t = datetime(2026, 10, 28, 23, 30, tzinfo=UTC)
    (b,) = verify.backup_days(_backup(tmp_path, rows[:1], [t]), [])
    assert b.day == date(2026, 10, 29)


# --- the script ----------------------------------------------------------------


@pytest.fixture
def script():
    sys.path.insert(0, str(ROOT / "jobs"))
    try:
        import verify_record

        yield verify_record
    finally:
        sys.path.remove(str(ROOT / "jobs"))


def test_the_script_exits_zero_on_the_committed_record(script, capsys):
    assert script.main(["--frozen", str(FROZEN)]) == 0
    out = capsys.readouterr().out
    for day in ("2026-10-28", "2026-10-29", "2026-10-30"):
        assert day in out
    assert "missing days: none" in out


def test_the_script_markdown_reports_the_gap(script, capsys):
    args = ["--frozen", str(FROZEN), "--markdown", "--today", "2026-11-21"]
    assert script.main(args) == 0
    out = capsys.readouterr().out
    assert "| total | 321 |" in out
    assert "Missing days: none" in out
    # no backups given, so the last day is the last stamped file, 30 Oct
    assert "Days since then, to 2026-11-21: 22." in out


def test_the_script_exits_one_on_a_tampered_file(script, tmp_path, capsys):
    src = FROZEN / "dk1-2026-10-28.json"
    rows = json.loads(src.read_text())
    rows[0]["q50"] = "5.0"
    dst = tmp_path / src.name
    dst.write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    assert script.main(["--frozen", str(tmp_path)]) == 1
    assert "bad 1" in capsys.readouterr().out


# --- one call per slot, and each row in its own day's file -----------------------------


def _copy_day(tmp_path, src_name, dst_name, monkeypatch):
    """Copy a committed day file to `dst_name` with a fresh .sha256, and treat
    every proof as pending (the copy has none)."""
    src = FROZEN / src_name
    for name in (src_name, dst_name):
        dst = tmp_path / name
        shutil.copy(src, dst)
        digest = hashlib.sha256(dst.read_bytes()).hexdigest()
        Path(f"{dst}.sha256").write_text(f"{digest}  {name}\n")
    monkeypatch.setattr(verify, "_proof_state", lambda path: ("pending", []))


def test_the_committed_record_has_one_call_per_slot_and_every_row_on_its_day():
    assert verify.duplicate_slots(FROZEN) == []
    reports = verify.verify_dir(FROZEN)
    assert all(r.off_day == [] for r in reports)


def test_a_copied_day_file_is_caught_twice(tmp_path, monkeypatch, script):
    _copy_day(tmp_path, "dk1-2026-10-28.json", "dk1-2026-11-02.json", monkeypatch)
    dups = verify.duplicate_slots(tmp_path)
    assert len(dups) == 12  # the 12 rows of 28 Oct appear in both files
    assert all(len(key) == 4 for key in dups)
    assert dups == sorted(dups)
    by_day = {r.day: r for r in verify.verify_dir(tmp_path)}
    assert by_day[date(2026, 10, 28)].off_day == []
    copy = by_day[date(2026, 11, 2)]
    assert copy.off_day == list(range(12))  # every row is dated four days early
    assert copy.bad_hashes == [] and not copy.ok
    assert by_day[date(2026, 10, 28)].ok
    assert script.main(["--frozen", str(tmp_path)]) == 1


def test_the_script_names_duplicate_slots_and_the_off_day_column(
    tmp_path, monkeypatch, script, capsys
):
    _copy_day(tmp_path, "dk1-2026-10-28.json", "dk1-2026-11-02.json", monkeypatch)
    script.main(["--frozen", str(tmp_path), "--markdown", "--today", "2026-11-21"])
    out = capsys.readouterr().out
    assert "| off day |" in out
    assert "Duplicate slots: 12" in out
    script.main(["--frozen", str(FROZEN), "--markdown", "--today", "2026-11-21"])
    assert "Duplicate slots: none" in capsys.readouterr().out


def test_the_off_day_tolerance_is_sixty_seconds(tmp_path, monkeypatch):
    # 28 Oct 2026 is a Copenhagen day (UTC+2). Midnight at its start is 22:00 UTC
    # on the 27th. 30 s before it is inside the tolerance, 2 min before is not.
    src = FROZEN / "dk1-2026-10-28.json"
    rows = json.loads(src.read_text())[:2]
    start = datetime(2026, 10, 28, tzinfo=verify.COPENHAGEN)
    rows[0]["data_cutoff"] = (start - timedelta(seconds=30)).isoformat()
    rows[1]["data_cutoff"] = (start - timedelta(seconds=120)).isoformat()
    for row in rows:
        row["sha256"] = verify.canonical_sha256(row)
    dst = tmp_path / src.name
    dst.write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    monkeypatch.setattr(verify, "_proof_state", lambda path: ("pending", []))
    assert verify.verify_file(dst).off_day == [1]
    # the same at the end of the day: 30 s into the next day is inside, 2 min is not
    end = start + timedelta(days=1)
    rows[0]["data_cutoff"] = (end + timedelta(seconds=30)).isoformat()
    rows[1]["data_cutoff"] = (end + timedelta(seconds=120)).isoformat()
    for row in rows:
        row["sha256"] = verify.canonical_sha256(row)
    dst.write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
    assert verify.verify_file(dst).off_day == [1]
