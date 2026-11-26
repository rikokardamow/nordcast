"""Refresh the readme's scorecard and docs/scorecard-detail.md from the scored
record and commit them.

Runs from ops/run_jobs.sh after the daily stamp; ops/run_jobs.sh pushes.
Prints "Scorecard" when the readme changed.
"""

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from _common import DB_URL

from nordcast import gitid, scorecard

README = Path("README.md")
DETAIL = Path("docs/scorecard-detail.md")

now = datetime.now(UTC)
with psycopg.connect(DB_URL) as conn:
    rows = conn.execute(scorecard.QUERY).fetchall()
    # Each method's on-time share counts from its own first call.
    due = {}
    for kind, method in sorted({(r[2], r[3]) for r in rows}):
        for h, n in scorecard.due_since(conn, now, kind, method).items():
            due[(kind, method, h)] = n
    table = scorecard.lines(rows, due)
    status_rows = conn.execute(scorecard.STATUS_QUERY).fetchall()
    pnl = scorecard.hold_pnl(
        scorecard.pnl_calls(conn, conn.execute(scorecard.PNL_QUERY).fetchall())
    )
note = scorecard.record_note(
    status_rows, scorecard.stamped_hashes("forecasts/frozen"), now
)
old = README.read_text()
new = scorecard.replace(
    old,
    scorecard.markdown(table)
    + "\n"
    + scorecard.markdown_pnl(pnl)
    + "\n"
    + scorecard.footer(rows, now)
    + " "
    + note
    + "\n",
)
detail = scorecard.detail_page(rows, now)
if new != old or not DETAIL.exists() or DETAIL.read_text() != detail:
    README.write_text(new)
    DETAIL.write_text(detail)
    msg = f"Scorecard {now:%Y-%m-%d}"
    subprocess.run(["git", "add", str(DETAIL)], check=True)
    commit = ["git", *gitid.IDENTITY, "commit", "-q", "-m", msg, "--"]
    subprocess.run([*commit, str(README), str(DETAIL)], check=True)
    print(msg)
