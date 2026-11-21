"""Score every frozen call whose ISP has a first print."""

from datetime import UTC, datetime

import psycopg
from _common import DB_URL

from nordcast import schedule, score
from nordcast.runlog import logged

now = datetime.now(UTC)
with (
    logged(lambda: psycopg.connect(DB_URL), "score") as run,
    psycopg.connect(DB_URL) as conn,
):
    written, refused = 0, []
    for isp in schedule.due_for_score(conn, now):
        status, n = score.score_isp(conn, isp, now)
        written += n
        if status == "no_first_print":
            refused.append(isp)
    conn.commit()
    run.detail = f"{written} scores"
    if refused:
        # Their first print is an estimated backfill vintage: never scored.
        shown = ", ".join(f"{i:%Y-%m-%d %H:%M}" for i in refused[:5])
        more = f" and {len(refused) - 5} more" if len(refused) > 5 else ""
        run.detail += (
            f"; {len(refused)} ISPs not scored, first print is estimated: {shown}{more}"
        )
    if not written:
        run.nothing_due(run.detail)
    print(f"score: {run.detail}")
