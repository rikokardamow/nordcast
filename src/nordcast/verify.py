"""Check the frozen record offline, with nothing but the committed files.

The README says the calls were frozen and hashed before each deadline and that
nothing was changed afterwards. This module lets a stranger check that, read
only and without a network or a database:

- every row's own `sha256` recomputes from its canonical JSON;
- the file's sha256 matches the `.sha256` beside it;
- the `.ots` proof is for that file (its digest equals the file's) and says
  whether a Bitcoin block attestation is in it (no block lookup: that needs a
  network, see `nordcast.stamp.check`);
- every row was frozen at least its horizon ahead of its target
  (`data_cutoff`, the time the freeze read its data, is `target - horizon` or
  earlier) and before the ISP's gate (`release`, the ISP start minus one
  minute);
- every row's `data_cutoff` falls on its own file's Copenhagen day (give or
  take 60 s, so a freeze read just before midnight and committed just after
  passes);
- no slot (target, horizon, source, method) is called twice across the files:
  the database's `forecast_one_call` constraint, checked without the database;
- which Copenhagen days are present, and which are missing between the first
  and the last.

The files are written after midnight, so they show the rows existed by the
morning after. The time before each gate is shown by the database clock, which
is not in the files; `backup_days` reads the hourly backups for that (the
`frozen_at` of each row) and lists days that were frozen but never written to
a stamped file. The backups are read only.
"""

import csv
import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from opentimestamps.core.op import OpSHA256
from opentimestamps.core.timestamp import DetachedTimestampFile

from nordcast import stamp
from nordcast.calendar import COPENHAGEN


def canonical_sha256(row):
    """The hash `freeze.make_row` puts in a row: sha256 of the row without its
    own `sha256` key, as sorted-key compact JSON."""
    body = {k: v for k, v in row.items() if k != "sha256"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def gate(row):
    """The deadline the row was frozen against: the `release` field is
    'dk1_isp <ISO time>' and that time is the ISP start minus one minute."""
    return datetime.fromisoformat(row["release"].split(" ", 1)[1])


OFF_DAY_TOLERANCE = timedelta(seconds=60)


def _midnight(day):
    """Copenhagen midnight at the start of `day`, as UTC."""
    return datetime(day.year, day.month, day.day, tzinfo=COPENHAGEN).astimezone(UTC)


def _off_day(times, day):
    """Indexes of `times` outside `day`'s Copenhagen day by more than 60 s: a
    row can't have been frozen on a day other than its file's. The day runs from
    one wall-clock midnight to the next (23 to 25 h at a clock change)."""
    start, end = _midnight(day), _midnight(day + timedelta(days=1))
    return [
        i
        for i, t in enumerate(times)
        if not (start - OFF_DAY_TOLERANCE <= t < end + OFF_DAY_TOLERANCE)
    ]


def _row_checks(rows, times):
    """Indexes of rows with a wrong hash, rows frozen too close to the target
    for their horizon, and rows frozen at or after the gate. `times[i]` is the
    time row i was frozen (or read its data)."""
    bad, late, after = [], [], []
    for i, (row, t) in enumerate(zip(rows, times, strict=True)):
        if canonical_sha256(row) != row.get("sha256"):
            bad.append(i)
        target = datetime.fromisoformat(row["target_period"])
        if target - t < timedelta(minutes=row["horizon_min"]):
            late.append(i)
        if t >= gate(row):
            after.append(i)
    return bad, late, after


def _counts(rows):
    return Counter((r["source_kind"], r["method"], r["horizon_min"]) for r in rows)


@dataclass
class FileReport:
    path: Path
    day: date
    rows: int
    bad_hashes: list  # row indexes whose sha256 does not recompute
    late: list  # rows frozen less than horizon_min before the target
    after_gate: list  # rows whose data_cutoff is at or after the gate
    file_sha256_ok: bool
    proof: str  # missing | mismatch | pending | attested
    bitcoin_heights: list = field(default_factory=list)
    counts: Counter = field(default_factory=Counter)
    row_hashes: frozenset = frozenset()
    earliest_margin_s: float | None = None  # smallest gate - data_cutoff
    off_day: list = field(
        default_factory=list
    )  # rows whose data_cutoff is off the file's day

    @property
    def ok(self):
        return (
            not self.bad_hashes
            and not self.late
            and not self.after_gate
            and not self.off_day
            and self.file_sha256_ok
            and self.proof in ("pending", "attested")
        )


def _file_digest_ok(path):
    sha = Path(f"{path}.sha256")
    if not sha.exists():
        return False
    stated = sha.read_text().split()
    return bool(stated) and stated[0] == hashlib.sha256(path.read_bytes()).hexdigest()


def _proof_state(path):
    """Offline: 'missing', 'mismatch' (the proof is for other bytes), 'pending'
    (calendars only) or 'attested' (a Bitcoin block attestation is inside).
    Returns (state, [heights])."""
    ots = stamp.proof_path(path)
    if not ots.exists():
        return "missing", []
    proof = stamp.read(ots)
    with open(path, "rb") as fd:
        digest = DetachedTimestampFile.from_fd(OpSHA256(), fd).file_digest
    if digest != proof.file_digest:
        return "mismatch", []
    heights = sorted({h for h, _ in stamp.bitcoin_heights(ots)})
    return ("attested" if heights else "pending"), heights


def verify_file(path):
    path = Path(path)
    rows = json.loads(path.read_text())
    day = date.fromisoformat(path.name.removeprefix("dk1-").removesuffix(".json"))
    cutoffs = [datetime.fromisoformat(r["data_cutoff"]) for r in rows]
    bad, late, after = _row_checks(rows, cutoffs)
    margins = [gate(r) - c for r, c in zip(rows, cutoffs, strict=True)]
    state, heights = _proof_state(path)
    return FileReport(
        path=path,
        day=day,
        rows=len(rows),
        bad_hashes=bad,
        late=late,
        after_gate=after,
        off_day=_off_day(cutoffs, day),
        file_sha256_ok=_file_digest_ok(path),
        proof=state,
        bitcoin_heights=heights,
        counts=_counts(rows),
        row_hashes=frozenset(r["sha256"] for r in rows),
        earliest_margin_s=min(m.total_seconds() for m in margins) if margins else None,
    )


def verify_dir(folder):
    return sorted(
        (verify_file(p) for p in Path(folder).glob("dk1-*.json")),
        key=lambda r: r.day,
    )


def duplicate_slots(folder):
    """The (target_period, horizon_min, source_kind, method) keys that appear
    more than once across all the day files in `folder`, sorted. The database
    refuses a second call for a slot; this is the same rule without it, so a
    copied or doubled file can't pass for a record of one call per slot."""
    seen = Counter()
    for path in Path(folder).glob("dk1-*.json"):
        for r in json.loads(path.read_text()):
            seen[
                (r["target_period"], r["horizon_min"], r["source_kind"], r["method"])
            ] += 1
    return sorted(key for key, n in seen.items() if n > 1)


def missing_days(reports):
    """Calendar days strictly between the first and the last file with no file."""
    if not reports:
        return []
    have = {r.day for r in reports}
    first, last = min(have), max(have)
    return [
        first + timedelta(days=k)
        for k in range(1, (last - first).days)
        if first + timedelta(days=k) not in have
    ]


def total_counts(reports):
    total = Counter()
    for r in reports:
        total.update(r.counts)
    return total


# --- the hourly backups: the database clock's view -----------------------------


@dataclass
class BackupDay:
    day: date  # Copenhagen day of frozen_at
    rows: int
    bad_hashes: int  # payload does not recompute to its sha256
    column_mismatch: int  # the sha256 column differs from the payload's
    after_gate: int  # frozen_at at or after the gate
    late: int  # frozen less than horizon_min before the target
    first_frozen: datetime
    last_frozen: datetime
    row_hashes: frozenset
    has_file: bool = False
    file_matches: bool | None = None  # same set of row hashes as the day's file

    @property
    def unstamped(self):
        return not self.has_file


def _parse_ts(text):
    return datetime.fromisoformat(text).astimezone(UTC)


def backup_days(backup_dir, reports=()):
    """The frozen rows in a `nordcast-backups` checkout, grouped by Copenhagen
    day of `frozen_at`. Read only. `reports` (from `verify_dir`) marks which
    days have a stamped file and whether the file holds exactly these rows."""
    by_file = {r.day: r for r in reports}
    groups = {}
    for csv_path in sorted(Path(backup_dir, "data", "forecast").glob("*.csv")):
        with open(csv_path, newline="") as fd:
            for rec in csv.DictReader(fd):
                frozen = _parse_ts(rec["frozen_at"])
                groups.setdefault(frozen.astimezone(COPENHAGEN).date(), []).append(
                    (frozen, rec["sha256"], json.loads(rec["payload"]))
                )
    out = []
    for day in sorted(groups):
        items = sorted(groups[day], key=lambda t: t[0])
        rows = [payload for _, _, payload in items]
        bad, late, after = _row_checks(rows, [f for f, _, _ in items])
        report = by_file.get(day)
        hashes = frozenset(h for _, h, _ in items)
        out.append(
            BackupDay(
                day=day,
                rows=len(items),
                bad_hashes=len(bad),
                column_mismatch=sum(h != p.get("sha256") for _, h, p in items),
                after_gate=len(after),
                late=len(late),
                first_frozen=items[0][0],
                last_frozen=items[-1][0],
                row_hashes=hashes,
                has_file=report is not None,
                file_matches=None if report is None else report.row_hashes == hashes,
            )
        )
    return out


def days_since(last_day, today):
    return (today - last_day).days


# --- the report ----------------------------------------------------------------


def _stamp_col(report):
    if report.proof == "attested":
        return "attested (block " + ", ".join(map(str, report.bitcoin_heights)) + ")"
    return report.proof


def markdown(reports, backups=(), today=None, archive_last=None, duplicates=()):
    lines = [
        (
            "| day | rows | bad row hashes | frozen late | at or after gate | off day"
            " | file hash ok | proof |"
        ),
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in reports:
        lines.append(
            f"| {r.day} | {r.rows} | {len(r.bad_hashes)} | {len(r.late)} |"
            f" {len(r.after_gate)} | {len(r.off_day)} |"
            f" {'yes' if r.file_sha256_ok else 'NO'} |"
            f" {_stamp_col(r)} |"
        )
    lines.append(f"| total | {sum(r.rows for r in reports)} | | | | | | |")
    lines += ["", "| source | method | horizon (min) | rows |", "|---|---|---|---|"]
    for (kind, method, horizon), n in sorted(total_counts(reports).items()):
        lines.append(f"| {kind} | {method} | {horizon} | {n} |")
    gaps = missing_days(reports)
    lines += ["", "Missing days: " + (", ".join(map(str, gaps)) if gaps else "none")]
    lines.append(
        f"Duplicate slots: {len(duplicates)}" if duplicates else "Duplicate slots: none"
    )
    if reports:
        tightest = min(
            r.earliest_margin_s for r in reports if r.earliest_margin_s is not None
        )
        lines.append(
            f"Tightest freeze in the files: {tightest:.0f} s before its gate"
            " (data_cutoff, the time the freeze read its data)."
        )
    if backups:
        lines += [
            "",
            "Hourly backups, by the database clock (`frozen_at`):",
            "",
            (
                "| day | rows | bad hashes | sha256 column differs | at or after gate"
                " | frozen late | last freeze (UTC) | stamped file |"
            ),
            "|---|---|---|---|---|---|---|---|",
        ]
        for b in backups:
            if not b.has_file:
                file_col = "none: frozen but not stamped"
            else:
                file_col = "same rows" if b.file_matches else "DIFFERENT rows"
            lines.append(
                f"| {b.day} | {b.rows} | {b.bad_hashes} | {b.column_mismatch} |"
                f" {b.after_gate} | {b.late} | {b.last_frozen:%Y-%m-%d %H:%M} |"
                f" {file_col} |"
            )
    last = [r.last_frozen for r in backups]
    last_day = (
        max(last).astimezone(COPENHAGEN).date()
        if last
        else (max(r.day for r in reports) if reports else None)
    )
    if last_day and today:
        lines += [
            "",
            (
                f"Last day with a frozen call: {last_day}."
                f" Days since then, to {today}: {days_since(last_day, today)}."
            ),
        ]
    if archive_last:
        lines.append(f"Last commit in the feed archive: {archive_last}.")
    return "\n".join(lines) + "\n"
