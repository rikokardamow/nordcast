"""The readme's scorecard, computed from the scored record.

One line per horizon for the headline and for each challenger. The skill
columns are the pre-registered statistics (notes/preregistration.md, with
amendment 1): pinball against persistence, pinball against persistence_ar1
(the second condition), Brier against persistence, and Brier against
direction_climatology. Each is, per ISP, d = loss(bar) - loss(method),
averaged per Copenhagen day, and the mean daily d with a day-block bootstrap
90 % interval (10,000 draws, seed 20261029). A challenger's missing call is
filled with persistence's loss, against any bar, so a miss never helps it.
Positive is better than the bar.

Reported beside the bootstrap, never as the test: a Diebold-Mariano p-value
for the pinball difference against persistence (`dm`) and a Kupiec p-value for
the q10-q90 coverage against its 80 % level (`kupiec`). The pass rule is the
bootstrap interval, as pre-registered.

The running numbers count from each method's first call. The pre-registered
window, which opens on a challenger's first full day, belongs to the test and
is not computed here.

The pre-registered traded number (notes/preregistration.md: "10 MW in the
called direction, settled at the first-print imbalance price vs day-ahead"),
reported beside the test and never as it: `hold_pnl`, under the limits in
notes/limits.md. Paper only; no output is a recommendation.

Standard library only, so it runs in the plain job environment.
"""

import json
import math
import random
import re
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from nordcast import calendar

COPENHAGEN = ZoneInfo("Europe/Copenhagen")
HORIZONS = (15, 30, 60)
DRAWS = 10_000
SEED = 20261029
START, END = "<!-- scorecard -->", "<!-- /scorecard -->"

QUERY = (
    "select r.period_end, f.horizon_min, f.source_kind, f.method,"
    " (s.pinball_q10 + s.pinball_q50 + s.pinball_q90) / 3, s.brier,"
    " s.direction_hit, s.covered"
    " from forecast f join release r using (release_id)"
    " join score s using (forecast_id)"
    " where s.status = 'scored' and r.release_kind = 'dk1_isp'"
)

# Every frozen model and challenger call, scored or not, for `record_note`.
STATUS_QUERY = (
    "select f.sha256, r.period_end, s.status"
    " from forecast f join release r using (release_id)"
    " left join score s using (forecast_id)"
    " where r.release_kind = 'dk1_isp' and f.source_kind in ('model', 'challenger')"
)
# The traded number's constants are copies of the replay's (pnl.py, positions.py,
# layers/systematic.py), which need numpy and pandas; a test keeps them equal.
SIZE_MW = 10.0
SLIPPAGE_EUR_MWH = 2.0  # a stated assumption: day-ahead bid/offer and imbalance fees
DAILY_LOSS_LIMIT_EUR = 5000.0  # notes/limits.md
USUAL_STEPS = {15: 4, 30: 5, 60: 7}  # latest known ISP to target, in ISPs
GUARDRAIL_CAP = 0.25  # one ISP behind: a quarter of the size
ISP_HOURS = 0.25
IMBALANCE_PRICE = "energinet.dk1.imbalance_price_eur"
DA_PRICE = "energinet.dk1.da_price_eur"
VOLUME = "energinet.dk1.satisfied_demand"  # baselines.TARGET

# Every scored headline and challenger call, for `pnl_calls`.
PNL_QUERY = (
    "select r.period_end, f.horizon_min, f.source_kind, f.method, f.direction,"
    " f.data_cutoff"
    " from forecast f join release r using (release_id)"
    " join score s using (forecast_id)"
    " where s.status = 'scored' and r.release_kind = 'dk1_isp'"
    " and f.source_kind in ('model', 'challenger')"
)
UNSCORED_AFTER = timedelta(days=14)  # `schedule.due_for_score` looks back this far


def bootstrap(daily, draws=DRAWS, seed=SEED):
    """(mean, 5th, 95th percentile) of the mean of `daily`, resampling days."""
    if not daily:
        return None
    rng = random.Random(seed)
    n = len(daily)
    means = sorted(sum(rng.choices(daily, k=n)) / n for _ in range(draws))
    return sum(daily) / n, means[int(0.05 * draws)], means[int(0.95 * draws) - 1]


def skill(bar, method, fill=None):
    """bar, method, fill: {isp: loss}. Mean daily d with its interval. A
    missing call takes `fill`'s loss (persistence's; the bar's own if None);
    an ISP with neither is left out."""
    by_day = defaultdict(list)
    for isp, loss_bar in bar.items():
        if loss_bar is None:
            continue
        loss = method.get(isp)
        if loss is None:
            loss = loss_bar if fill is None else fill.get(isp)
        if loss is None:
            continue
        d = float(loss_bar) - float(loss)
        by_day[isp.astimezone(COPENHAGEN).date()].append(d)
    return bootstrap([sum(v) / len(v) for _, v in sorted(by_day.items())])


def dm(d, lags=None):
    """Diebold-Mariano test of equal expected loss. `d` is the per-ISP loss
    difference in ISP order (bar - method; positive favours the method).
    Returns (statistic, two-sided p), or None when there is no variation or
    too little data: fewer than 10 differences with the default lags, or no
    more than `lags + 1` with lags given.

    The variance of the mean is the Bartlett-weighted (Newey-West) long-run
    variance of d over n, with `lags` defaulting to int(4 (n/100)^(2/9)). The
    p-value is from the normal distribution with no small-sample correction,
    which is close to the exact one at the hundreds of ISPs a day gives.
    Consecutive ISPs are treated as adjacent even across a day with no calls."""
    n = len(d)
    if lags is None:
        if n < 10:
            return None
        lags = int(4 * (n / 100) ** (2 / 9))
    elif n <= lags + 1:
        return None
    mean = sum(d) / n
    dev = [x - mean for x in d]
    gamma = [sum(dev[t] * dev[t - k] for t in range(k, n)) / n for k in range(lags + 1)]
    long_run = gamma[0] + 2 * sum(
        (1 - k / (lags + 1)) * gamma[k] for k in range(1, lags + 1)
    )
    if long_run <= 1e-12 * max(1.0, mean * mean):
        return None
    stat = mean / math.sqrt(long_run / n)
    return stat, math.erfc(abs(stat) / math.sqrt(2))


def kupiec(inside, level=0.8):
    """Kupiec's unconditional-coverage likelihood-ratio test: do `inside`
    (True when the actual fell inside the band) occur at the band's nominal
    `level`? Returns (LR, p) with p from chi-square, one degree of freedom,
    or None for fewer than 10 bands."""
    n = len(inside)
    if n < 10:
        return None
    x = sum(bool(i) for i in inside)

    def term(count, observed, expected):
        return 0.0 if count == 0 else count * math.log(observed / expected)

    lr = 2 * (term(x, x / n, level) + term(n - x, (n - x) / n, 1 - level))
    lr = 0.0 if abs(lr) < 1e-9 else lr  # rounding at a perfect fit
    return lr, math.erfc(math.sqrt(lr / 2))


def _dm_series(bar, method):
    """Per-ISP differences, in ISP order, over the ISPs the bar scored. A
    missing call takes the bar's loss, as `skill` does."""
    return [
        float(bar[i]) - float(method[i] if method.get(i) is not None else bar[i])
        for i in sorted(bar)
        if bar[i] is not None
    ]


def _from(losses, start):
    """`losses` without the ISPs before `start`."""
    return {isp: v for isp, v in losses.items() if isp >= start}


def _p(test):
    return None if test is None else test[1]


def _label(kind, method):
    """The line a call belongs to: the headline, a challenger by name, or one
    of the three bars; None for anything else."""
    if kind == "model":
        return "headline"
    if kind == "challenger":
        return f"{method} (challenger)"
    return {
        "persistence": "bar",
        "persistence_ar1": "ar1",
        "direction_climatology": "climatology",
    }.get(method)


def lines(rows, due):
    """rows: QUERY's rows. due: {(source_kind, method, horizon): calls due so
    far} (each method counts from its own first call), or {horizon: n} for one
    count shared by every method. -> table dicts."""
    calls = defaultdict(dict)  # (h, label) -> {isp: row}
    keys = {}
    for isp, h, kind, method, pinball, brier, hit, covered in rows:
        label = _label(kind, method)
        if label is None:
            continue
        calls[(h, label)][isp] = (pinball, brier, hit, covered)
        keys[label] = (kind, method)
    out = []
    for h in HORIZONS:
        pers = calls.get((h, "bar"), {})
        bar = {isp: v[0] for isp, v in pers.items()}
        bar_brier = {isp: v[1] for isp, v in pers.items()}
        ar1 = {isp: v[0] for isp, v in calls.get((h, "ar1"), {}).items()}
        clim = {isp: v[1] for isp, v in calls.get((h, "climatology"), {}).items()}
        for (hh, label), got in sorted(calls.items()):
            if hh != h or label in ("bar", "ar1", "climatology"):
                continue
            pinball = {i: v[0] for i, v in got.items()}
            brier = {i: v[1] for i, v in got.items()}
            hits = [v[2] for v in got.values() if v[2] is not None]
            cov = [v[3] for v in got.values() if v[3] is not None]
            n_due = due.get((*keys[label], h), due.get(h))
            start = min(got)  # running numbers count from the method's first call
            bar_m = _from(bar, start)
            bar_brier_m = _from(bar_brier, start)
            ar1_m = _from(ar1, start)
            clim_m = _from(clim, start)
            out.append(
                {
                    "horizon": h,
                    "method": label,
                    "calls": len(got),
                    "direction_hit": sum(hits) / len(hits) if hits else None,
                    "skill": skill(bar_m, pinball),
                    "dm_p": _p(dm(_dm_series(bar_m, pinball))),
                    "pinball_vs_ar1": skill(ar1_m, pinball, fill=bar_m),
                    "brier_vs_persistence": skill(bar_brier_m, brier),
                    "brier_vs_climatology": skill(clim_m, brier, fill=bar_brier_m),
                    "coverage": sum(cov) / len(cov) if cov else None,
                    "coverage_p": _p(kupiec([bool(c) for c in cov])),
                    "on_time": len(got) / n_due if n_due else None,
                    "since": min(got).astimezone(COPENHAGEN).date(),
                }
            )
    return out


BLOCK = 4  # hours per block of the Copenhagen day


def coverage_by_block(rows):
    """Coverage of q10-q90 and direction hit by 4-hour Copenhagen block of the
    target ISP, for the headline and each challenger at each horizon. `rows`
    are QUERY's. Each method counts its own scored calls, so a challenger
    starts at its first call, as in `lines`. A block with fewer than 10 bands
    has no Kupiec p. A band that covers 80 % overall and 60 % in the morning
    ramp is the usual failure of a persistence band; the one number hides it."""
    cells = defaultdict(list)  # (h, label, block) -> [(hit, covered)]
    for isp, h, kind, method, _, _, hit, covered in rows:
        label = _label(kind, method)
        if label is None or label in ("bar", "ar1", "climatology"):
            continue
        block = isp.astimezone(COPENHAGEN).hour // BLOCK
        cells[(h, label, block)].append((hit, covered))
    out = []
    for (h, label, block), got in sorted(cells.items()):
        hits = [x for x, _ in got if x is not None]
        cov = [bool(c) for _, c in got if c is not None]
        out.append(
            {
                "horizon": h,
                "method": label,
                "block": f"{block * BLOCK:02d}–{(block + 1) * BLOCK:02d}",
                "n": len(got),
                "direction_hit": sum(hits) / len(hits) if hits else None,
                "coverage": sum(cov) / len(cov) if cov else None,
                "coverage_p": _p(kupiec(cov)),
            }
        )
    return out


def _pct(x):
    return "–" if x is None else f"{100 * x:.1f} %"


def _skill(s):
    return "–" if s is None else f"{s[0]:+.1f} MW ({s[1]:+.1f} to {s[2]:+.1f})"


def _brier(s):
    return "–" if s is None else f"{s[0]:+.3f} ({s[1]:+.3f} to {s[2]:+.3f})"


def _pvalue(p):
    if p is None:
        return "–"
    return "p<0.001" if p < 0.001 else f"p={p:.2f}" if p >= 0.005 else f"p={p:.3f}"


def markdown(table):
    head = (
        "| horizon | method | calls | direction hit | pinball vs persistence"
        " (90 % CI; DM p) | pinball vs ar(1) (90 % CI) | Brier vs persistence"
        " | Brier vs climatology | coverage q10–q90 (Kupiec p) | on-time"
        " | live since |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|\n"
    )
    if not table:
        return (
            head + "| – | no scored calls yet | – | – | – | – | – | – | – | – | – |\n"
        )
    return head + "".join(
        f"| {r['horizon']} min | {r['method']} | {r['calls']:,} |"
        f" {_pct(r['direction_hit'])} |"
        f" {_skill(r['skill'])}; {_pvalue(r['dm_p'])} |"
        f" {_skill(r['pinball_vs_ar1'])} |"
        f" {_brier(r['brier_vs_persistence'])} | {_brier(r['brier_vs_climatology'])} |"
        f" {_pct(r['coverage'])}; {_pvalue(r['coverage_p'])} |"
        f" {_pct(r['on_time'])} | {r['since']:%-d %b %Y} |\n"
        for r in table
    )


def markdown_blocks(table):
    head = (
        "| horizon | method | block (Copenhagen) | calls"
        " | coverage q10–q90 (Kupiec p) | direction hit |\n"
        "|---|---|---|---|---|---|\n"
    )
    if not table:
        return head + "| – | no scored calls yet | – | – | – | – |\n"
    return head + "".join(
        f"| {r['horizon']} min | {r['method']} | {r['block']} | {r['n']:,} |"
        f" {_pct(r['coverage'])}; {_pvalue(r['coverage_p'])} |"
        f" {_pct(r['direction_hit'])} |\n"
        for r in table
    )


def markdown_pnl(table):
    """`hold_pnl`'s table, for the readme beside the scorecard."""
    head = (
        "Paper P&L of the pre-registered rule, 10 MW held into imbalance (EUR):\n\n"
        "| horizon | method | ISPs | positioned | no price | gross EUR | net EUR"
        " | net EUR per positioned ISP | loss-limit days |\n"
        "|---|---|---|---|---|---|---|---|---|\n"
    )
    if not table:
        return head + "| – | no scored calls yet | – | – | – | – | – | – | – |\n"
    return head + "".join(
        f"| {h} min | {label} | {r['isps']:,} | {r['positioned']:,} |"
        f" {r['no_price']:,} | {r['gross_eur']:,.0f} | {r['net_eur']:,.0f} |"
        f" {'–' if r['net_per_positioned'] is None else format(r['net_per_positioned'], ',.2f')} |"
        f" {r['limit_days']} |\n"
        for (h, label), r in sorted(table.items())
    )


def detail_page(rows, now):
    """docs/scorecard-detail.md: the readme's scorecard split by 4-hour
    Copenhagen block. Written by jobs/scorecard.py beside the readme."""
    return (
        "# Scorecard detail\n\n"
        "Coverage of the q10–q90 band and direction hit by 4-hour block of the"
        " target ISP's Copenhagen time, for the headline and each challenger."
        " The readme gives one coverage number per method and horizon; a band"
        " that covers 80 % overall can still cover far less at one time of day."
        " The Kupiec p-value tests each block's coverage against the band's 80 %"
        " level and is reported beside the pre-registered test, never as it."
        " A block with fewer than 10 calls has no p-value.\n\n"
        + markdown_blocks(coverage_by_block(rows))
        + "\n"
        + footer(rows, now)
        + "\n"
    )


def footer(rows, now):
    """The line under the table that says how fresh it is: the last scored ISP
    (Copenhagen time) and the day the table was generated."""
    generated = f"Table generated {now:%-d %b %Y}."
    if not rows:
        return f"No scored calls yet. {generated}"
    last = max(r[0] for r in rows).astimezone(COPENHAGEN)
    return f"Last scored call: {last:%-d %b %Y %H:%M} Copenhagen time. {generated}"


def stamped_hashes(folder):
    """The row `sha256` of every call in the stamped `dk1-*.json` files of
    `folder`: what a stranger can check against the published proof."""
    out = set()
    for path in Path(folder).glob("dk1-*.json"):
        out.update(row["sha256"] for row in json.loads(path.read_text()))
    return out


def record_note(status_rows, stamped, now):
    """Two kinds of call the table hides, said plainly. `status_rows` are
    STATUS_QUERY's rows (sha256, ISP start, score status or None); `stamped`
    is `stamped_hashes`. A scored call is counted from the database, so it can
    sit in no stamped file yet (it was frozen after midnight). A frozen call
    with no first print is waiting for one for 14 days, the look-back of
    `schedule.due_for_score`, and after that it is never scored."""
    scored = [r for r in status_rows if r[2] == "scored"]
    unstamped = sum(1 for r in scored if r[0] not in stamped)
    waiting = sum(
        1 for r in status_rows if r[2] != "scored" and now - r[1] <= UNSCORED_AFTER
    )
    lost = sum(
        1 for r in status_rows if r[2] != "scored" and now - r[1] > UNSCORED_AFTER
    )
    return (
        f"Of {len(scored)} scored calls in the table, {unstamped}"
        f" {'is' if unstamped == 1 else 'are'} frozen in the database but not yet"
        f" in a stamped file. {waiting} frozen"
        f" {'call is' if waiting == 1 else 'calls are'} waiting for a first print;"
        f" {lost} frozen {'call has' if lost == 1 else 'calls have'} had none"
        " recorded for over 14 days and will not be scored."
    )


def hold_pnl(calls):
    """The pre-registered paper P&L, per (horizon, method): hold 10 MW in the
    called direction for the ISP, bought at day-ahead and settled at the
    first-print imbalance price, so a long earns 0.25 h x (imbalance - day-ahead)
    EUR per MW, less slippage on |position| x 0.25 MWh. `calls` are
    (isp, horizon, label, direction, steps, imbalance, day_ahead), steps being
    the ISPs from the latest known volume to the target at the freeze.

    The limits of notes/limits.md apply to every ISP, in ISP order within a
    Copenhagen day, for each method and horizon on its own: a feed one ISP
    stale caps the position at a quarter of the size and two or more flatten
    it; once the day's net reaches the loss limit every later ISP that day is
    flat, and the day counts once in `limit_days`. A call with no price pair
    earns nothing and is counted in `no_price`; one with no known steps takes
    no position. Returns {(horizon, label): {isps, positioned, no_price,
    gross_eur, net_eur, net_per_positioned, limit_days}}."""
    days = defaultdict(list)
    for call in calls:
        isp, h, label = call[:3]
        days[(h, label, isp.astimezone(COPENHAGEN).date())].append(call)
    out = {}
    for (h, label, _), day in sorted(days.items(), key=lambda kv: kv[0][:2]):
        r = out.setdefault(
            (h, label),
            {"isps": 0, "positioned": 0, "no_price": 0, "gross_eur": 0.0,
             "net_eur": 0.0, "limit_days": 0},
        )  # fmt: skip
        running, stopped = 0.0, False
        for _, _, _, direction, steps, imb, da in sorted(day, key=lambda c: c[0]):
            r["isps"] += 1
            if imb is None or da is None:
                r["no_price"] += 1
                continue
            pos = SIZE_MW * {"up": 1, "down": -1}.get(direction, 0)
            behind = None if steps is None else steps - USUAL_STEPS[h]
            if behind is None or behind >= 2:
                pos = 0.0
            elif behind == 1:
                pos = max(-GUARDRAIL_CAP * SIZE_MW, min(GUARDRAIL_CAP * SIZE_MW, pos))
            if stopped or pos == 0:
                continue
            gross = pos * ISP_HOURS * (float(imb) - float(da))
            net = gross - abs(pos) * ISP_HOURS * SLIPPAGE_EUR_MWH
            r["positioned"] += 1
            r["gross_eur"] += gross
            r["net_eur"] += net
            running += net
            if running <= -DAILY_LOSS_LIMIT_EUR:
                stopped = True
                r["limit_days"] += 1
    for r in out.values():
        r["net_per_positioned"] = (
            r["net_eur"] / r["positioned"] if r["positioned"] else None
        )
    return out


def pnl_calls(conn, rows):
    """`hold_pnl`'s calls from PNL_QUERY's rows (ISP, horizon, kind, method,
    direction, data_cutoff). The imbalance price is the ISP's earliest vintage
    (an estimated one from the record's start on is no price, as in the score),
    the day-ahead price is what was known when it printed, and the steps are
    counted as the freeze counted them: from the latest volume known at the
    call's `data_cutoff`, within the 3 h before it."""
    from nordcast import score, store  # not at import: the module is stdlib only

    prices, steps, out = {}, {}, []
    for isp, h, kind, method, direction, cutoff in rows:
        label = _label(kind, method)
        if isp not in prices:
            first = score.first_print(conn, IMBALANCE_PRICE, isp)
            prices[isp] = (None, None)
            if first and not (first[1] == "estimated" and isp >= score.RECORD_START):
                imb = store.value_asof(conn, IMBALANCE_PRICE, isp, first[0])
                da = store.value_asof(conn, DA_PRICE, isp, first[0])
                if imb is not None and da is not None:
                    prices[isp] = (float(imb), float(da))
        if (isp, cutoff) not in steps:
            known = store.history_asof(
                conn, VOLUME, cutoff - timedelta(hours=3), cutoff, cutoff
            )
            steps[(isp, cutoff)] = (
                round((isp - max(known)) / timedelta(minutes=15)) if known else None
            )
        out.append((isp, h, label, direction, steps[(isp, cutoff)], *prices[isp]))
    return out


def replace(readme, table_md):
    """The readme with the text between the markers swapped for `table_md`."""
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    if not pattern.search(readme):
        raise ValueError(f"readme has no {START} ... {END} block")
    return pattern.sub(lambda _: f"{START}\n{table_md}{END}", readme)


def due_since(conn, now, source_kind="model", method="model"):
    """{horizon: calls whose freeze window has passed since this method's own
    first freeze}. The headline starts 28 Oct; a challenger starts when it did.
    Counted from the clock (`calendar.due_count`), not from the release table,
    which holds only the days the freeze job ran: a call not frozen in its
    window is a miss, so a day the jobs never ran still counts as due."""
    first = conn.execute(
        "select min(r.period_end) from forecast f join release r using (release_id)"
        " where f.source_kind = %s and f.method = %s",
        (source_kind, method),
    ).fetchone()[0]
    if first is None:
        return {}
    return {h: calendar.due_count(first, now, h) for h in HORIZONS}
