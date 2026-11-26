import itertools
from datetime import UTC, date, datetime, timedelta

import pytest

from nordcast.calendar import due_count, isp_release, isp_releases, isps


@pytest.mark.parametrize(
    "day, n",
    [(date(2026, 3, 29), 92), (date(2026, 10, 25), 100), (date(2026, 10, 28), 96)],
)
def test_isps_in_a_copenhagen_day(day, n):
    starts = isps(day)
    assert len(starts) == n
    assert all(b - a == timedelta(minutes=15) for a, b in itertools.pairwise(starts))


def test_day_starts_at_copenhagen_midnight():
    assert isps(date(2026, 10, 25))[0] == datetime(2026, 10, 24, 22, 0, tzinfo=UTC)
    assert isps(date(2026, 10, 26))[0] == datetime(2026, 10, 25, 23, 0, tzinfo=UTC)


def test_due_one_minute_before_start():
    r = isp_release(datetime(2026, 10, 28, 12, 0, tzinfo=UTC))
    assert r.scheduled_at == datetime(2026, 10, 28, 11, 59, tzinfo=UTC)
    assert r.scheduled_local == datetime(2026, 10, 28, 12, 59)
    assert r.basis == "isp"


def test_the_repeated_october_hour_keeps_distinct_deadlines():
    day = isp_releases(date(2026, 10, 25), date(2026, 10, 25))
    assert len({r.scheduled_at for r in day}) == 100
    # 02:14 Copenhagen happens twice; the two ISPs are an hour apart in UTC.
    twice = [r for r in day if r.scheduled_local == datetime(2026, 10, 25, 2, 14)]
    assert [r.scheduled_at.hour for r in twice] == [0, 1]


def test_due_count():
    # (12:00 + 15 min on 26 Nov - 19:45 on 28 Oct) = 28 days 16 h 30 min
    # = 28 * 96 + 66 ISPs, so 2754 steps and 2755 starts including the first.
    first = datetime(2026, 10, 28, 19, 45, tzinfo=UTC)
    now = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
    assert due_count(first, now, 15) == 2755
    assert due_count(first, now, 30) == 2756
    assert due_count(first, now, 60) == 2758
    # one UTC day from midnight: starts 00:00 ... 00:15 next day = 97 steps, 98 starts
    day = datetime(2026, 11, 2, tzinfo=UTC)
    assert due_count(day, day + timedelta(days=1), 15) == 98
    # nothing is due before the first window has opened
    assert due_count(day, datetime(2026, 11, 1, 23, tzinfo=UTC), 15) == 0
    # the 25-hour Copenhagen day of 25 Oct 2026: starts before 23:00Z, so the
    # last start is 22:45Z and its window closed at 22:30Z
    start = datetime(2026, 10, 24, 22, tzinfo=UTC)
    last_window = datetime(2026, 10, 25, 22, 30, tzinfo=UTC)
    assert due_count(start, last_window, 15) == 100 == len(isps(date(2026, 10, 25)))
