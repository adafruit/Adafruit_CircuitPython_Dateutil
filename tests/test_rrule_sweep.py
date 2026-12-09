# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: MIT
"""Exhaustive sweeps of single ``by*`` values against python-dateutil, on both backends.

Each value of ``bymonthday``, ``byyearday``, ``byweekno`` (with every ``wkst``), nth weekday,
``byeaster`` and ``bysetpos`` is run over leap and non-leap years and across year ends,
where the per-year masks matter.
"""

import datetime as std

import pytest
from dateutil import rrule as D

from adafruit_dateutil import rrule as A


def _fields(dts):
    return [(d.year, d.month, d.day, d.hour, d.minute, d.second) for d in dts]


def _compare(backend, take=60, **kw):
    kd = dict(kw)
    ka = dict(kw)
    for key in ("dtstart", "until"):
        if key in kw:
            v = kw[key]
            ka[key] = backend.datetime(v.year, v.month, v.day, v.hour, v.minute)
    if "byweekday" in kw:
        kd["byweekday"] = [D.weekdays[w](n) for w, n in kw["byweekday"]]
        ka["byweekday"] = [A.weekdays[w](n) for w, n in kw["byweekday"]]
    want = _take(D.rrule(**kd), take)
    got = _take(A.rrule(**ka), take)
    assert _fields(got) == _fields(want), kw
    return len(want)


def _take(rule, n):
    out = []
    for x in rule:
        out.append(x)
        if len(out) >= n:
            break
    return out


START = std.datetime(1999, 1, 1, 9)  # non-leap, then leap 2000, then 2001
UNTIL = std.datetime(2001, 12, 31, 23)


def test_bymonthday(backend):
    found = 0
    for day in list(range(-31, 0)) + list(range(1, 32)):
        for freq in (A.MONTHLY, A.YEARLY, A.DAILY):
            found += _compare(backend, freq=freq, bymonthday=day, dtstart=START, until=UNTIL)
    assert found > 2000


def test_byyearday(backend):
    for day in list(range(-366, 0)) + list(range(1, 367)):
        _compare(backend, freq=A.YEARLY, byyearday=day, dtstart=START, until=UNTIL)
    # Weekly and daily periods that cross the new year use the mask's extra 7 days.
    for year in (1999, 2000, 2003, 2004):
        start = std.datetime(year, 12, 20, 9)
        until = std.datetime(year + 1, 1, 12, 9)
        for day in list(range(-366, -358)) + list(range(-10, 0)) + [1, 2, 3, 7, 360, 365, 366]:
            for wkst in range(7):
                _compare(
                    backend, freq=A.WEEKLY, byyearday=day, wkst=wkst, dtstart=start, until=until
                )
            _compare(backend, freq=A.DAILY, byyearday=day, dtstart=start, until=until)


@pytest.mark.parametrize("wkst", range(7))
def test_byweekno(backend, wkst):
    for week in list(range(-53, 0)) + list(range(1, 54)):
        _compare(
            backend,
            take=30,
            freq=A.YEARLY,
            byweekno=week,
            wkst=wkst,
            dtstart=std.datetime(2000, 1, 1, 9),
            until=std.datetime(2029, 12, 31),
        )


def test_nth_weekday(backend):
    for wd in range(7):
        for n in (1, 2, 3, 4, 5, -1, -2, -3, -4, -5):
            _compare(backend, freq=A.MONTHLY, byweekday=[(wd, n)], dtstart=START, until=UNTIL)
            _compare(
                backend,
                freq=A.YEARLY,
                bymonth=(2, 11),
                byweekday=[(wd, n)],
                dtstart=START,
                until=UNTIL,
            )
        for n in (1, 2, 26, 52, 53, -1, -2, -26, -52, -53):
            _compare(
                backend,
                freq=A.YEARLY,
                byweekday=[(wd, n)],
                dtstart=START,
                until=std.datetime(2010, 1, 1),
            )


def test_byeaster(backend):
    for offset in range(-79, 250, 3):
        _compare(
            backend, freq=A.YEARLY, byeaster=offset, dtstart=START, until=std.datetime(2030, 1, 1)
        )


def test_bysetpos(backend):
    workdays = [(w, None) for w in range(5)]
    for pos in list(range(-23, 0)) + list(range(1, 24)):
        _compare(
            backend, freq=A.MONTHLY, byweekday=workdays, bysetpos=pos, dtstart=START, until=UNTIL
        )
        _compare(
            backend,
            freq=A.WEEKLY,
            byweekday=workdays,
            bysetpos=(pos % 6) or 1,
            dtstart=START,
            until=UNTIL,
        )
    for pos in (1, 2, -1, -2, 6, -6):  # 6 times a day: a 7th never matches (runs to 9999)
        _compare(
            backend,
            freq=A.DAILY,
            byhour=(8, 12, 17),
            byminute=(0, 30),
            bysetpos=pos,
            dtstart=START,
            until=std.datetime(1999, 1, 20),
        )
