"""Check the frozen record offline: recompute every hash and read the proofs.

    uv run python jobs/verify_record.py                 # one line per day
    uv run python jobs/verify_record.py --markdown      # the full report
    uv run python jobs/verify_record.py --markdown --backups ~/nordcast-backups

Exits 0 when every file in forecasts/frozen has matching row hashes, no row
frozen late or at or after its gate, every row on its own file's day, no slot
called twice across the files, a matching .sha256 and a .ots proof for the same
bytes (pending or attested). Reads only; no network, no database.
With --backups it also reads the hourly backups (read only) to list days that
were frozen but never written to a stamped file, and any hash that fails there.
"""

import argparse
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from nordcast import verify


def last_commit(repo):
    """Time of the newest commit in a git checkout, read only; None if unknown."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "log", "-1", "--format=%cI"],
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return out or None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--frozen", default="forecasts/frozen", type=Path)
    ap.add_argument("--markdown", action="store_true", help="print the full report")
    ap.add_argument("--backups", type=Path, help="a nordcast-backups checkout")
    ap.add_argument("--archive", type=Path, help="a nordcast-archive checkout")
    ap.add_argument("--today", help="YYYY-MM-DD for the gap line (default: today, UTC)")
    args = ap.parse_args(argv)

    reports = verify.verify_dir(args.frozen)
    duplicates = verify.duplicate_slots(args.frozen)
    backups = verify.backup_days(args.backups, reports) if args.backups else []
    today = (
        datetime.fromisoformat(args.today).date()
        if args.today
        else datetime.now(UTC).date()
    )
    if args.markdown:
        print(
            verify.markdown(
                reports,
                backups,
                today=today,
                archive_last=last_commit(args.archive) if args.archive else None,
                duplicates=duplicates,
            )
        )
    else:
        for r in reports:
            print(
                f"{r.day}  rows {r.rows}  bad {len(r.bad_hashes)}  late {len(r.late)}"
                f"  after gate {len(r.after_gate)}  off day {len(r.off_day)}"
                f"  file hash {'ok' if r.file_sha256_ok else 'BAD'}  proof {r.proof}"
            )
        gaps = verify.missing_days(reports)
        print("missing days: " + (", ".join(map(str, gaps)) if gaps else "none"))
        print(f"duplicate slots: {len(duplicates) or 'none'}")
    problems = [r for r in reports if not r.ok]
    backup_bad = [b for b in backups if b.bad_hashes or b.column_mismatch]
    if not reports:
        print("no frozen files found", file=sys.stderr)
        return 1
    return 1 if problems or backup_bad or duplicates else 0


if __name__ == "__main__":
    sys.exit(main())
