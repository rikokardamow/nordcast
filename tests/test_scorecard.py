import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from nordcast import calendar, freeze, schedule, scorecard, store
from nordcast.calendar import COPENHAGEN

T0 = datetime(2026, 11, 2, 0, tzinfo=UTC)
ISP = timedelta(minutes=15)


def test_bootstrap_is_seeded_and_brackets_the_mean():
    daily = [1.0, 2.0, 3.0, 4.0, 5.0]
    mean, lo, hi = scorecard.bootstrap(daily)
    assert mean == 3.0 and lo < mean < hi
    assert scorecard.bootstrap(daily) == (mean, lo, hi)
    assert scorecard.bootstrap([]) is None


def test_a_missed_challenger_call_is_scored_as_persistence():
    bar = {T0: 10.0, T0 + ISP: 10.0}
    assert scorecard.skill(bar, {T0: 4.0})[0] == pytest.approx(3.0)  # (6 + 0) / 2


def test_lines_compare_each_method_with_the_bar():
    rows = []
    for k in range(8):
        isp = T0 + k * ISP
        rows += [
            (isp, 15, "model", "model", 10.0, 0.5, True, True),
            (isp, 15, "baseline", "persistence", 10.0, 0.5, True, True),
            (isp, 15, "challenger", "lightgbm_v1", 8.0, 0.4, k % 2 == 0, False),
        ]
    table = scorecard.lines(rows, {15: 10})
    by = {r["method"]: r for r in table}
    assert set(by) == {"headline", "lightgbm_v1 (challenger)"}
    assert by["headline"]["skill"][0] == 0
    assert by["lightgbm_v1 (challenger)"]["skill"][0] == pytest.approx(2.0)
    assert by["lightgbm_v1 (challenger)"]["direction_hit"] == 0.5
    assert by["headline"]["on_time"] == 0.8


def test_replace_swaps_only_the_marked_block():
    readme = f"top\n{scorecard.START}\nold\n{scorecard.END}\nbottom\n"
    out = scorecard.replace(readme, scorecard.markdown([]))
    assert out.startswith("top\n") and out.endswith("bottom\n")
    assert "no scored calls yet" in out and "old" not in out
    with pytest.raises(ValueError):
        scorecard.replace("no markers", "x")


def test_brier_against_persistence_and_climatology():
    rows = []
    for k in range(8):
        isp = T0 + k * ISP
        rows += [
            (isp, 15, "model", "model", 10.0, 1.0, True, True),
            (isp, 15, "baseline", "persistence", 10.0, 1.0, True, True),
            (isp, 15, "baseline", "direction_climatology", None, 0.6, False, None),
            (isp, 15, "challenger", "lightgbm_v1", 9.0, 0.55, True, True),
        ]
    table = scorecard.lines(rows, {15: 8})
    assert {r["method"] for r in table} == {"headline", "lightgbm_v1 (challenger)"}
    (c,) = [r for r in table if r["method"] == "lightgbm_v1 (challenger)"]
    assert c["brier_vs_persistence"][0] == pytest.approx(0.45)
    assert c["brier_vs_climatology"][0] == pytest.approx(0.05)
    assert "+0.050" in scorecard.markdown(table)


def test_a_missed_call_takes_persistence_against_climatology_too():
    pers = {T0: 1.0, T0 + ISP: 1.0}
    clim = {T0: 0.6, T0 + ISP: 0.6}
    # one call made (0.5), one missed: filled with persistence's 1.0, not clim's
    got = scorecard.skill(clim, {T0: 0.5}, fill=pers)
    assert got[0] == pytest.approx((0.1 - 0.4) / 2)


# --- the second pre-registered condition, Diebold-Mariano, Kupiec ---------------


def test_dm_hand_worked():
    # d = [2, 0, 2, 0]: mean 1, deviations [1, -1, 1, -1], gamma_0 = 4/4 = 1.
    # No lags: variance of the mean = 1/4, statistic 1 / 0.5 = 2.0,
    # two-sided normal p = erfc(2 / sqrt 2) = 0.0455.
    stat, p = scorecard.dm([2, 0, 2, 0], lags=0)
    assert stat == pytest.approx(2.0)
    assert p == pytest.approx(0.0455, rel=1e-3)
    # One lag: gamma_1 = (-1 - 1 - 1) / 4 = -0.75, Bartlett weight 1 - 1/2 = 0.5,
    # long-run variance 1 + 2 * 0.5 * -0.75 = 0.25, variance of the mean 0.0625,
    # statistic 1 / 0.25 = 4.0, p = erfc(4 / sqrt 2) = 6.3e-5.
    stat, p = scorecard.dm([2, 0, 2, 0], lags=1)
    assert stat == pytest.approx(4.0)
    assert p == pytest.approx(6.3e-5, rel=1e-2)
    assert scorecard.dm([1] * 10) is None  # no variation
    assert scorecard.dm([1, 2]) is None  # too few for the default lags
    assert scorecard.dm([2, 0], lags=1) is None  # no more than lags + 1


def test_dm_p_value_for_a_known_statistic():
    # z = 1.96 is the textbook two-sided 5 % point: erfc(1.96 / sqrt 2) = 0.04999579.
    import math

    assert math.erfc(1.96 / math.sqrt(2)) == pytest.approx(0.05, abs=1e-4)


def test_dm_matches_statsmodels_newey_west():
    pytest.importorskip("numpy")
    import numpy as np
    from statsmodels.api import OLS
    from statsmodels.stats.sandwich_covariance import cov_hac

    rng = np.random.default_rng(7)
    noise = rng.normal(size=300)
    d = 0.15 + noise + 0.5 * np.roll(noise, 1)  # autocorrelated, positive mean
    for lags in (0, 2, 6):
        res = OLS(d, np.ones(len(d))).fit()
        se = float(np.sqrt(cov_hac(res, nlags=lags, use_correction=False)[0, 0]))
        stat, _ = scorecard.dm(list(d), lags=lags)
        assert stat == pytest.approx(d.mean() / se, rel=1e-9)


def test_kupiec_hand_worked():
    # 80 of 100 inside at the 80 % level is the null itself: LR 0, p 1.
    lr, p = scorecard.kupiec([True] * 80 + [False] * 20)
    assert lr == 0.0 and p == 1.0
    # 95 of 100: LR = 2 [95 ln(0.95/0.80) + 5 ln(0.05/0.20)]
    #               = 2 [16.3258 - 6.9315] = 18.79; chi-square(1) p = 1.5e-5.
    lr, p = scorecard.kupiec([True] * 95 + [False] * 5)
    assert lr == pytest.approx(18.79, abs=0.01)
    assert p < 1e-4
    # 72 of 100: LR = 2 [72 ln 0.9 + 28 ln 1.4] = 3.6705, p = 0.0554.
    lr, p = scorecard.kupiec([True] * 72 + [False] * 28)
    assert lr == pytest.approx(3.6705, abs=1e-3)
    assert p == pytest.approx(0.0554, abs=5e-4)
    assert scorecard.kupiec([True] * 100)[1] < 1e-9  # an all-inside band is rejected
    assert scorecard.kupiec([True] * 5) is None


def test_kupiec_matches_scipy_chi_square():
    stats = pytest.importorskip("scipy.stats")
    for x in (60, 72, 85, 95):
        lr, p = scorecard.kupiec([True] * x + [False] * (100 - x))
        assert p == pytest.approx(float(stats.chi2.sf(lr, 1)), rel=1e-9)


def test_pinball_vs_ar1_fills_a_missed_call_with_persistence():
    isps = [T0, T0 + ISP, T0 + 2 * ISP]
    rows = []
    for isp in isps:
        rows += [
            (isp, 15, "baseline", "persistence", 11.0, 0.5, True, True),
            (isp, 15, "baseline", "persistence_ar1", 10.0, 0.5, True, True),
        ]
    rows += [
        (isps[0], 15, "challenger", "lightgbm_v1", 8.0, 0.4, True, True),
        (isps[1], 15, "challenger", "lightgbm_v1", 12.0, 0.4, True, True),
    ]  # the third call is missing
    (c,) = [r for r in scorecard.lines(rows, {15: 3}) if "challenger" in r["method"]]
    # d = ar1 - challenger = [2, -2], and the miss takes persistence's 11: 10 - 11 = -1.
    # The one Copenhagen day averages to -1/3.
    assert c["pinball_vs_ar1"] == pytest.approx((-1 / 3, -1 / 3, -1 / 3), abs=1e-3)
    assert c["skill"][0] == pytest.approx((3 - 1 + 0) / 3)  # against persistence


def test_the_ar1_bar_is_not_a_line_of_its_own():
    rows = []
    for k in range(4):
        isp = T0 + k * ISP
        rows += [
            (isp, 15, "baseline", "persistence", 10.0, 0.5, True, True),
            (isp, 15, "baseline", "persistence_ar1", 9.0, 0.5, True, True),
            (isp, 15, "model", "model", 10.0, 0.5, True, True),
        ]
    table = scorecard.lines(rows, {15: 4})
    assert [r["method"] for r in table] == ["headline"]
    # The headline is persistence: vs the bar it is 0, vs ar(1) it is 9 - 10 = -1.
    assert table[0]["skill"][0] == 0
    assert table[0]["pinball_vs_ar1"][0] == pytest.approx(-1.0)


def test_on_time_uses_the_methods_own_start():
    rows = []
    for k in range(5):
        isp = T0 + k * ISP
        rows += [
            (isp, 15, "model", "model", 10.0, 0.5, True, True),
            (isp, 15, "baseline", "persistence", 10.0, 0.5, True, True),
            (isp, 15, "challenger", "lightgbm_v1", 9.0, 0.4, True, True),
        ]
    due = {("model", "model", 15): 10, ("challenger", "lightgbm_v1", 15): 5}
    by = {r["method"]: r for r in scorecard.lines(rows, due)}
    assert by["headline"]["on_time"] == 0.5
    assert by["lightgbm_v1 (challenger)"]["on_time"] == 1.0


def test_dm_and_coverage_p_are_in_the_lines_and_the_table():
    rows = []
    for k in range(120):
        isp = T0 + k * ISP
        rows += [
            (isp, 15, "baseline", "persistence", 10.0 + k % 3, 0.5, True, True),
            (isp, 15, "challenger", "lightgbm_v1", 8.0 + k % 5, 0.4, True, k % 5 != 0),
        ]
    (c,) = scorecard.lines(rows, {15: 120})
    assert 0 < c["dm_p"] < 1
    assert c["coverage"] == pytest.approx(0.8)
    assert c["coverage_p"] == pytest.approx(1.0)  # exactly the nominal 80 %
    md = scorecard.markdown([c])
    assert "pinball vs ar(1)" in md and "Kupiec p" in md and "DM p" in md
    assert "p=1.00" in md


def test_p_values_are_formatted_in_the_table():
    assert scorecard._pvalue(0.0455) == "p=0.05"
    assert scorecard._pvalue(0.0004) == "p<0.001"
    assert scorecard._pvalue(None) == "–"


def test_footer_says_how_fresh_the_table_is():
    now = datetime(2026, 11, 22, 9, 30, tzinfo=UTC)
    assert (
        scorecard.footer([], now) == "No scored calls yet. Table generated 22 Nov 2026."
    )
    rows = [
        (T0, 15, "model", "model", 10.0, 0.5, True, True),
        (T0 + 5 * ISP, 15, "model", "model", 10.0, 0.5, True, True),
    ]
    # T0 + 75 min = 01:15 UTC on 2 Nov 2026, which is 02:15 in Copenhagen (UTC+1)
    assert scorecard.footer(rows, now) == (
        "Last scored call: 2 Nov 2026 02:15 Copenhagen time. Table generated 22 Nov 2026."
    )


def test_the_footer_sits_inside_the_markers():
    readme = f"top\n{scorecard.START}\nold\n{scorecard.END}\nbottom\n"
    block = scorecard.markdown([]) + "\n" + scorecard.footer([], T0) + "\n"
    out = scorecard.replace(readme, block)
    assert "No scored calls yet. Table generated 2 Nov 2026." in out
    assert (
        out.index(scorecard.START)
        < out.index("Table generated")
        < out.index(scorecard.END)
    )


def test_a_challenger_is_not_scored_before_its_first_call():
    a = T0 + timedelta(hours=10)  # 2 Nov, Copenhagen
    b = a + timedelta(days=1)
    rows = []
    for isp in (a, b):
        rows += [
            (isp, 15, "baseline", "persistence", 10.0, 2.0, True, True),
            (isp, 15, "baseline", "persistence_ar1", 8.0, 0.5, True, True),
            (isp, 15, "baseline", "direction_climatology", None, 0.6, False, None),
            (isp, 15, "model", "model", 10.0, 2.0, True, True),
        ]
    rows.append((b, 15, "challenger", "lightgbm_v1", 6.0, 0.5, True, True))
    by = {r["method"]: r for r in scorecard.lines(rows, {15: 2})}
    c = by["lightgbm_v1 (challenger)"]
    # Only b counts: the day before the challenger's first call is not a miss.
    assert c["skill"][0] == pytest.approx(4.0)  # 10 - 6
    assert c["pinball_vs_ar1"][0] == pytest.approx(2.0)  # 8 - 6
    assert c["brier_vs_climatology"][0] == pytest.approx(0.1)  # 0.6 - 0.5
    assert c["brier_vs_persistence"][0] == pytest.approx(1.5)  # 2.0 - 0.5
    # The headline starts at the bar's own first ISP, so nothing moves for it.
    h = by["headline"]
    assert h["skill"][0] == 0
    assert h["pinball_vs_ar1"][0] == pytest.approx(-2.0)  # 8 - 10


def test_due_since_counts_the_calendar_not_the_release_rows(db):
    # Release rows exist only for 24-27 Oct. Freeze one headline call on the
    # 26th and ask three days later: the due count must follow the clock.
    (release,) = schedule.due_for_freeze(
        db, datetime(2026, 10, 26, 9, 44, tzinfo=UTC), 15
    )
    target = release[1]
    at = target + timedelta(minutes=1)
    row = freeze.make_row({"kind": "dk1_isp", "scheduled_at": release[2]}, target, 15, at,
                          "model", "model", "frozen", {"point": 1.0})  # fmt: skip
    db.execute("set session_replication_role = replica")
    freeze.insert(db, release[0], row)
    db.execute("set session_replication_role = origin")
    now = target + timedelta(days=3)
    got = scorecard.due_since(db, now)
    assert got == {h: calendar.due_count(target, now, h) for h in (15, 30, 60)}
    (in_calendar,) = db.execute(
        "select count(*) from release where release_kind = 'dk1_isp'"
        " and period_end >= %s",
        (target,),
    ).fetchone()
    assert got[15] > in_calendar  # what the release table alone would give
    assert got[15] == 3 * 96 + 2  # 15 min later each day, the first start included


# --- which calls the table counts but no public file holds ----------------------

FROZEN = Path(__file__).parent.parent / "forecasts" / "frozen"


def test_record_note():
    rows = [
        ("a", T0, "scored"),
        ("b", T0 + ISP, "scored"),
        ("c", T0 + 2 * ISP, None),
        ("d", T0 - timedelta(days=20), None),
    ]
    now = T0 + timedelta(hours=1)
    assert scorecard.record_note(rows, {"a"}, now) == (
        "Of 2 scored calls in the table, 1 is frozen in the database but not yet in"
        " a stamped file. 1 frozen call is waiting for a first print; 1 frozen call"
        " has had none recorded for over 14 days and will not be scored."
    )


def test_record_note_uses_the_plural_when_the_number_is_not_one():
    rows = [
        ("a", T0, "scored"),
        ("b", T0 + ISP, "scored"),
        ("c", T0 + 2 * ISP, None),
        ("e", T0 + 3 * ISP, "print_missing"),  # any status but scored is unscored
        ("d", T0 - timedelta(days=20), None),
        ("f", T0 - timedelta(days=30), None),
    ]
    now = T0 + timedelta(hours=1)
    assert scorecard.record_note(rows, set(), now) == (
        "Of 2 scored calls in the table, 2 are frozen in the database but not yet in"
        " a stamped file. 2 frozen calls are waiting for a first print; 2 frozen"
        " calls have had none recorded for over 14 days and will not be scored."
    )
    assert scorecard.record_note([], set(), now).startswith(
        "Of 0 scored calls in the table, 0 are frozen"
    )


def test_the_stamped_hashes_are_the_published_rows():
    hashes = scorecard.stamped_hashes(FROZEN)
    assert len(hashes) == 12 + 204 + 105  # 28, 29 and 30 Oct
    first = json.loads((FROZEN / "dk1-2026-10-28.json").read_text())[0]["sha256"]
    assert first in hashes


def test_the_stamped_hashes_ignore_other_files(tmp_path):
    (tmp_path / "dk1-2026-11-02.json").write_text(json.dumps([{"sha256": "x"}]))
    (tmp_path / "dk1-2026-11-02.json.sha256").write_text("not a row file\n")
    (tmp_path / "notes.json").write_text(json.dumps([{"sha256": "y"}]))
    assert scorecard.stamped_hashes(tmp_path) == {"x"}
    assert scorecard.stamped_hashes(tmp_path / "missing") == set()


def test_the_record_note_sits_inside_the_markers():
    readme = f"top\n{scorecard.START}\nold\n{scorecard.END}\nbottom\n"
    note = scorecard.record_note([], set(), T0)
    block = scorecard.markdown([]) + "\n" + scorecard.footer([], T0) + " " + note + "\n"
    out = scorecard.replace(readme, block)
    assert (
        out.index(scorecard.START) < out.index("Of 0 scored") < out.index(scorecard.END)
    )


def test_status_query_lists_a_frozen_call_with_no_score(db):
    (release,) = schedule.due_for_freeze(
        db, datetime(2026, 10, 26, 9, 44, tzinfo=UTC), 15
    )
    target = release[1]
    at = target + timedelta(minutes=1)
    row = freeze.make_row({"kind": "dk1_isp", "scheduled_at": release[2]}, target, 15, at,
                          "model", "model", "frozen", {"point": 1.0})  # fmt: skip
    db.execute("set session_replication_role = replica")
    freeze.insert(db, release[0], row)
    db.execute("set session_replication_role = origin")
    assert db.execute(scorecard.STATUS_QUERY).fetchall() == [
        (row["sha256"], target, None)
    ]


# --- coverage by 4-hour Copenhagen block ----------------------------------------


def _block_rows(horizon=15, method=("model", "model")):
    """Three Copenhagen days (2-4 Nov, UTC+1), 16 ISPs in each 4-hour block a
    day, so 48 per block: every band covers in blocks 0-2 and none in 3-5.
    A direction hit on every fourth ISP."""
    rows = []
    for b in range(6):
        for d in range(3):
            for k in range(16):
                isp = datetime(
                    2026, 11, 2 + d, 4 * b + k // 4, 15 * (k % 4), tzinfo=COPENHAGEN
                )
                rows.append((isp, horizon, *method, 10.0, 0.5, k % 4 == 0, b < 3))
    return rows


def test_coverage_by_block_hand_worked():
    table = scorecard.coverage_by_block(_block_rows())
    assert [r["block"] for r in table] == [
        "00–04",
        "04–08",
        "08–12",
        "12–16",
        "16–20",
        "20–24",
    ]
    for i, r in enumerate(table):
        assert (r["horizon"], r["method"], r["n"]) == (15, "headline", 48)
        assert r["coverage"] == (1.0 if i < 3 else 0.0)
        assert r["direction_hit"] == 0.25  # 12 of 48
    # 48 of 48 inside at the 80 % level: LR = 2 * 48 * ln(1 / 0.8) = 21.42, so
    # p = erfc(sqrt(21.42 / 2)) = 3.7e-6; none inside: LR = 2 * 48 * ln(1 / 0.2)
    # = 154.5 and p is smaller still.
    assert table[0]["coverage_p"] == pytest.approx(3.7e-6, rel=0.05)
    assert all(r["coverage_p"] < 1e-4 for r in table)


def test_the_block_is_the_copenhagen_hour_not_the_utc_hour():
    # 23:30 UTC on 2 Nov is 00:30 on 3 Nov in Copenhagen: block 00-04, not 20-24.
    isp = datetime(2026, 11, 2, 23, 30, tzinfo=UTC)
    rows = [(isp, 15, "model", "model", 10.0, 0.5, True, True)]
    (r,) = scorecard.coverage_by_block(rows)
    assert r["block"] == "00–04" and r["n"] == 1
    assert r["coverage_p"] is None  # fewer than 10 bands: no Kupiec test
    # and in summer time 23:30 UTC is 01:30
    summer = datetime(2026, 7, 1, 23, 30, tzinfo=UTC)
    (r,) = scorecard.coverage_by_block(
        [(summer, 15, "model", "model", 1, 1, True, True)]
    )
    assert r["block"] == "00–04"


def test_coverage_by_block_keeps_horizons_and_methods_apart_and_skips_the_bars():
    rows = _block_rows(15) + _block_rows(30, ("challenger", "lightgbm_v1"))
    rows += _block_rows(15, ("baseline", "persistence"))
    table = scorecard.coverage_by_block(rows)
    assert {(r["horizon"], r["method"]) for r in table} == {
        (15, "headline"),
        (30, "lightgbm_v1 (challenger)"),
    }
    assert len(table) == 12


def test_coverage_by_block_markdown():
    md = scorecard.markdown_blocks(scorecard.coverage_by_block(_block_rows()))
    assert "| horizon | method | block (Copenhagen) |" in md
    assert "| 15 min | headline | 00–04 | 48 | 100.0 %; p<0.001 | 25.0 % |" in md
    assert "| 15 min | headline | 20–24 | 48 | 0.0 %; p<0.001 | 25.0 % |" in md
    assert "no scored calls yet" in scorecard.markdown_blocks([])


def test_the_detail_page_has_the_table_and_the_footer():
    rows = _block_rows()
    now = datetime(2026, 11, 22, 9, 30, tzinfo=UTC)
    page = scorecard.detail_page(rows, now)
    assert page.startswith("# Scorecard detail")
    assert "| 15 min | headline | 08–12 |" in page
    assert scorecard.footer(rows, now) in page


# --- the pre-registered traded number: 10 MW hold-into-imbalance ------------------

NOON = datetime(2026, 11, 2, 12, tzinfo=COPENHAGEN)  # a day with 96 ISPs, UTC+1


def _call(direction, imb, da, isp=NOON, h=15, label="headline", behind=0):
    steps = None if behind is None else {15: 4, 30: 5, 60: 7}[h] + behind
    return (isp, h, label, direction, steps, imb, da)


def test_hold_pnl_hand_worked():
    def one(*a, **k):
        return scorecard.hold_pnl([_call(*a, **k)])[(15, "headline")]

    # up 10 MW, imbalance 150 vs day-ahead 50: 10 x 0.25 x 100 = 250; slippage
    # 10 x 0.25 x 2 = 5; net 245
    r = one("up", 150, 50)
    assert (r["gross_eur"], r["net_eur"], r["positioned"]) == (250.0, 245.0, 1)
    assert (r["isps"], r["no_price"], r["limit_days"]) == (1, 0, 0)
    assert r["net_per_positioned"] == 245.0
    # down: -10 x 0.25 x 100 = -250 gross, -255 net
    r = one("down", 150, 50)
    assert (r["gross_eur"], r["net_eur"]) == (-250.0, -255.0)
    # none: nothing, not positioned
    r = one("none", 150, 50)
    assert (r["gross_eur"], r["net_eur"], r["positioned"], r["isps"]) == (
        0.0,
        0.0,
        0,
        1,
    )
    assert r["net_per_positioned"] is None
    # one ISP behind: 2.5 MW, gross 2.5 x 0.25 x 100 = 62.5, cost 1.25, net 61.25
    r = one("up", 150, 50, behind=1)
    assert (r["gross_eur"], r["net_eur"]) == (62.5, 61.25)
    # two ISPs behind: flat
    r = one("up", 150, 50, behind=2)
    assert (r["gross_eur"], r["net_eur"], r["positioned"]) == (0.0, 0.0, 0)
    # a call against the spread: 10 x 0.25 x (10 - 50) = -100, net -105
    r = one("up", 10, 50)
    assert (r["gross_eur"], r["net_eur"]) == (-100.0, -105.0)
    # no imbalance price, or no day-ahead price: counted, nothing added
    for call in (_call("up", None, 50), _call("up", 150, None)):
        r = scorecard.hold_pnl([call])[(15, "headline")]
        assert (r["no_price"], r["positioned"], r["net_eur"], r["isps"]) == (
            1,
            0,
            0.0,
            1,
        )
    # the 30 and 60 min horizons have their own usual steps (5 and 7)
    r = scorecard.hold_pnl([_call("up", 150, 50, h=60, behind=1)])[(60, "headline")]
    assert r["net_eur"] == 61.25
    # a call with no known history to count steps from takes no position
    r = scorecard.hold_pnl([_call("up", 150, 50, behind=None)])[(15, "headline")]
    assert r["positioned"] == 0


def test_hold_pnl_daily_loss_limit():
    # 25 down calls on one Copenhagen day, imbalance 100 above day-ahead: each
    # earns -10 x 0.25 x 100 = -250, costs 5, nets -255. After 19 the running
    # net is -4,845, after 20 it is -5,100 (<= -5,000), so ISPs 21 to 25 are flat.
    calls = [_call("down", 150, 50, isp=NOON + k * ISP) for k in range(25)]
    r = scorecard.hold_pnl(calls)[(15, "headline")]
    assert r["positioned"] == 20 and r["limit_days"] == 1 and r["isps"] == 25
    assert r["net_eur"] == pytest.approx(-5100.0)
    assert r["gross_eur"] == pytest.approx(-5000.0)
    # the next day starts again, and so does another method on the same day
    calls += [_call("down", 150, 50, isp=NOON + timedelta(days=1))]
    calls += [_call("down", 150, 50, label="m (challenger)")]
    got = scorecard.hold_pnl(calls)
    assert got[(15, "headline")]["positioned"] == 21
    assert got[(15, "m (challenger)")]["positioned"] == 1
    # calls handed in out of order are taken in ISP order
    got = scorecard.hold_pnl(list(reversed(calls)))
    assert got[(15, "headline")]["positioned"] == 21
    assert got[(15, "headline")]["net_eur"] == pytest.approx(-5100.0 - 255.0)


def test_hold_pnl_constants_are_copies_of_the_replays():
    pytest.importorskip("pandas")
    from nordcast import pnl, positions
    from nordcast.layers import systematic

    assert scorecard.SIZE_MW == positions.SIZE_MW
    assert scorecard.SLIPPAGE_EUR_MWH == pnl.SLIPPAGE_EUR_MWH
    assert scorecard.DAILY_LOSS_LIMIT_EUR == pnl.DAILY_LOSS_LIMIT_EUR
    assert scorecard.USUAL_STEPS == positions.USUAL_STEPS
    assert scorecard.GUARDRAIL_CAP == systematic.GUARDRAIL_CAP


def test_markdown_pnl():
    empty = scorecard.markdown_pnl({})
    assert (
        "| horizon | method | ISPs | positioned | no price | gross EUR | net EUR |"
        in empty
    )
    assert "net EUR per positioned ISP | loss-limit days |" in empty
    assert "no scored calls yet" in empty
    table = scorecard.hold_pnl(
        [_call("up", 150, 50), _call("down", 150, 50, isp=NOON + ISP)]
    )
    md = scorecard.markdown_pnl(table)
    assert "| 15 min | headline | 2 | 2 | 0 | 0 | -10 | -5.00 | 0 |" in md


def _obs(series, t, value, published, quality="exact"):
    return {"series_id": series, "observed_for": t, "value": value,
            "published_at": published, "vintage_quality": quality}  # fmt: skip


def test_pnl_calls_take_prices_from_the_first_print_and_steps_from_the_cutoff(db):
    from nordcast import baselines

    imb_s, da_s = "energinet.dk1.imbalance_price_eur", "energinet.dk1.da_price_eur"
    x = datetime(2026, 11, 2, 12, tzinfo=UTC)
    # the volume series: every ISP from 09:00 to 11:45 published 25 min after it starts
    obs = [
        _obs(baselines.TARGET, x - timedelta(hours=3) + k * ISP, 5.0,
             x - timedelta(hours=3) + k * ISP + timedelta(minutes=25))
        for k in range(12)
    ]  # fmt: skip
    # x: day-ahead the day before, imbalance 150 first printed at 12:35, revised later
    obs += [
        _obs(da_s, x, 50.0, x - timedelta(hours=23)),
        _obs(imb_s, x, 150.0, x + timedelta(minutes=35)),
        _obs(imb_s, x, 999.0, x + timedelta(hours=2)),
    ]
    # x2: the earliest imbalance vintage is an estimated backfill, so no price
    x2 = x + ISP
    obs += [_obs(da_s, x2, 50.0, x - timedelta(hours=23)),
            _obs(imb_s, x2, 80.0, x2 + timedelta(hours=1), "estimated")]  # fmt: skip
    # x3: no imbalance print at all
    x3 = x + 2 * ISP
    obs += [_obs(da_s, x3, 50.0, x - timedelta(hours=23))]
    store.insert_observations(db, obs)

    def row(isp, kind, method, cutoff_minutes):
        return (isp, 15, kind, method, "up", x - timedelta(minutes=cutoff_minutes))

    got = scorecard.pnl_calls(
        db,
        [
            row(x, "model", "model", 30),  # last known 11:00: 4 ISPs, usual for 15 min
            row(x, "challenger", "m1", 40),  # last known 10:45: 5 ISPs, one behind
            row(x, "challenger", "m2", 60),  # last known 10:30: 6 ISPs, two behind
            row(x2, "model", "model", 30),
            row(x3, "model", "model", 30),
        ],
    )
    # x2 and x3 are one and two ISPs later with the same cutoff: 5 and 6 ISPs
    # from the last known one. No usable imbalance print means no price pair.
    assert got == [
        (x, 15, "headline", "up", 4, 150.0, 50.0),
        (x, 15, "m1 (challenger)", "up", 5, 150.0, 50.0),
        (x, 15, "m2 (challenger)", "up", 6, 150.0, 50.0),
        (x2, 15, "headline", "up", 5, None, None),
        (x3, 15, "headline", "up", 6, None, None),
    ]
    # and through hold_pnl: 10 MW earns 250 - 5; one behind: 2.5 MW earns 61.25;
    # two behind: flat; the two with no price are counted
    table = scorecard.hold_pnl(got)
    head = table[(15, "headline")]
    assert (head["isps"], head["positioned"], head["no_price"]) == (3, 1, 2)
    assert head["net_eur"] == 245.0
    assert table[(15, "m1 (challenger)")]["net_eur"] == 61.25
    assert table[(15, "m2 (challenger)")]["positioned"] == 0
