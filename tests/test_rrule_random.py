# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: MIT
"""Randomized differential tests: ``adafruit_dateutil.rrule`` against python-dateutil.

Seeded random rules (every ``by*`` part, all frequencies, naive and aware starts, ``count``
and ``until``) are run through both libraries, on both datetime backends; the first
occurrences, ``str()``, ``rrulestr(str())``, the queries and ``rruleset`` merges must agree,
and so must the exception type when dateutil raises one.

A rule that can never match makes both libraries iterate up to year 9999 (``until`` is only
checked against occurrences), which takes minutes. The generator avoids most such rules and a
case on which dateutil needs more than ``SLOW_S`` seconds is skipped (and counted). Linux only
(``signal.setitimer``).
"""

import datetime as std
import random
import signal
import warnings

import pytest
from dateutil import rrule as D
from dateutil import tz as dtz

from adafruit_dateutil import rrule as A
from adafruit_dateutil import tz

N_RULES = 1200
TAKE = 40
SLOW_S = 0.15

# How far `until` lies after dtstart, per frequency, so that impossible rules end quickly.
_WINDOW_DAYS = (60 * 366, 12 * 366, 5 * 366, 3 * 366, 30, 2, 0.1)


def _subset(rnd, values, kmax):
    k = rnd.randint(1, kmax)
    picked = rnd.sample(values, k)
    return picked[0] if k == 1 and rnd.random() < 0.5 else tuple(picked)


def _random_rule(rnd):  # noqa: PLR0912 - one branch per rule part
    """A dict of rrule keywords, with stdlib datetimes and ints/(weekday, n) pairs."""
    freq = rnd.choice((0, 0, 1, 1, 1, 2, 2, 3, 3, 4, 5, 6))
    if rnd.random() < 0.08:
        year = rnd.randint(1, 9999)
    else:
        year = rnd.randint(1990, 2040)
    month = rnd.randint(1, 12)
    day = rnd.randint(1, 28 if month == 2 else 30)
    if rnd.random() < 0.15:
        day = rnd.randint(28, 31 if month != 2 else 29)
        try:
            std.date(year, month, day)
        except ValueError:
            day = 28
    kw = {"freq": freq}
    rare = 0.25 if freq >= 4 else 1.0  # date filters for sub-daily rules
    start = std.datetime(
        year, month, day, rnd.randint(0, 23), rnd.randint(0, 59), rnd.randint(0, 59)
    )
    kw["dtstart"] = start
    kw["interval"] = rnd.choice((1, 1, 1, 2, 3, 5)) if freq < 4 else rnd.choice((1, 2, 5, 7, 25))
    if rnd.random() < 0.3:
        kw["wkst"] = rnd.randint(0, 6)
    if rnd.random() < 0.3:
        kw["bymonth"] = _subset(rnd, list(range(1, 13)), 4)
    if rnd.random() < 0.25 * rare:
        kw["bymonthday"] = _subset(rnd, list(range(-31, 0)) + list(range(1, 32)), 4)
    if rnd.random() < 0.12 * rare:
        kw["byyearday"] = _subset(rnd, list(range(-366, 0)) + list(range(1, 367)), 4)
    if rnd.random() < 0.12 * rare:
        kw["byweekno"] = _subset(rnd, list(range(-53, 0)) + list(range(1, 54)), 3)
    if rnd.random() < 0.4:
        days = []
        # dateutil ANDs plain and nth weekdays of one rule (a Sunday that is also the 3rd
        # Thursday), which almost never matches: mostly keep to one kind per rule.
        nth = rnd.random() < 0.4
        for _ in range(rnd.randint(1, 3)):
            wd = rnd.randint(0, 6)
            r = rnd.random()
            if nth == (r < 0.05):
                days.append(wd if r < 0.7 else (wd, None))
            else:
                n = rnd.choice((1, 2, 3, 4, 5, -1, -2, -3, -5, 20, -20, 53, -53))
                days.append((wd, n))
        kw["byweekday"] = days[0] if len(days) == 1 and rnd.random() < 0.5 else days
    if rnd.random() < 0.06 * rare:
        kw["byeaster"] = _subset(rnd, list(range(-60, 61)), 3)
    if rnd.random() < 0.3 and freq <= 2 and ("byweekday" in kw or rnd.random() < 0.2):
        # positions need several candidates per period (here: weekdays)
        kw["bysetpos"] = _subset(rnd, list(range(-4, 0)) + list(range(1, 5)), 3)
    if rnd.random() < 0.15:
        kw["byhour"] = _subset(rnd, list(range(24)), 3)
    if rnd.random() < 0.15:
        kw["byminute"] = _subset(rnd, list(range(60)), 3)
    if rnd.random() < 0.15:
        kw["bysecond"] = _subset(rnd, list(range(60)), 3)
    if rnd.random() < 0.5:
        kw["count"] = rnd.randint(0, 30)
    try:
        kw["until"] = start + std.timedelta(days=_WINDOW_DAYS[freq] * rnd.uniform(0.2, 1.0))
    except OverflowError:
        kw["until"] = std.datetime(9999, 12, 31, 23, 59, 59)
    if rnd.random() < 0.1:
        kw["until"] = std.date(kw["until"].year, kw["until"].month, kw["until"].day)
    if rnd.random() < 0.1 and freq < 4:
        kw["dtstart"] = start.date()
    return kw


def _to(mod_weekdays, mod_datetime, mod_date, kw, tzinfo=None, until_tz=None):
    """The keywords for one library: weekday objects and date/datetime classes."""
    out = {}
    for key, value in kw.items():
        if key == "byweekday":
            seq = value if isinstance(value, list) else [value]
            conv = [v if isinstance(v, int) else mod_weekdays[v[0]](v[1]) for v in seq]
            value = conv if isinstance(value, list) else conv[0]  # noqa: PLW2901
        elif key in {"dtstart", "until"}:
            tzi = tzinfo if key == "dtstart" else until_tz
            if isinstance(value, std.datetime):
                value = mod_datetime(  # noqa: PLW2901
                    value.year,
                    value.month,
                    value.day,
                    value.hour,
                    value.minute,
                    value.second,
                    tzinfo=tzi,
                )
            else:
                value = mod_date(value.year, value.month, value.day)  # noqa: PLW2901
        out[key] = value
    return out


def _far_nth(kw):
    days = kw.get("byweekday")
    days = days if isinstance(days, list) else [days]
    return any(isinstance(d, tuple) and d[1] is not None and abs(d[1]) >= 6 for d in days)


def _fields(dts):
    return [(d.year, d.month, d.day, d.hour, d.minute, d.second) for d in dts]


def _run(make, take=TAKE):
    try:
        return _run_inner(make, take)
    except _Slow:
        raise


def _run_inner(make, take=TAKE):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            rule = make()
            out = []
            for x in rule:
                out.append(x)
                if len(out) >= take:
                    break
        return rule, out, None
    except _Slow:
        raise
    except Exception as e:  # noqa: BLE001 - the exception type is compared
        # dateutil's ParserError is a ValueError subclass; the port raises ValueError.
        return None, None, ValueError if isinstance(e, ValueError) else type(e)


class _Slow(Exception):
    pass


def _alarm(signum, frame):
    raise _Slow


def _run_bounded(make):
    """_run(make), or "slow" if it takes more than SLOW_S seconds."""
    old = signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, SLOW_S)
    try:
        return _run_inner(make)
    except _Slow:
        return "slow"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def _zones():
    return (None, tz.UTC, tz.gettz("America/New_York"), tz.tzoffset(None, 19800))


_DATE_FILTERS = ("bymonth", "bymonthday", "byyearday", "byweekno", "byeaster")
_REFERENCE = {}


def _reference(seed):
    """The random cases of one seed with dateutil's answers, computed once for both backends:
    [(kw, tzinfo, until_tz, answers)], number of slow cases skipped."""
    if seed in _REFERENCE:
        return _REFERENCE[seed]
    rnd = random.Random(seed)
    zones = _zones()
    cases = []
    slow = 0
    for _ in range(N_RULES // 4):
        kw = _random_rule(rnd)
        # More than two date filters together rarely match at all (and then both libraries
        # run on to year 9999).
        present = [k for k in _DATE_FILTERS if k in kw]
        for k in rnd.sample(present, max(0, len(present) - 2)):
            del kw[k]
        tzinfo = rnd.choice(zones) if isinstance(kw["dtstart"], std.datetime) else None
        if tzinfo is not None and not isinstance(kw["until"], std.datetime):
            kw["until"] = std.datetime(kw["until"].year, kw["until"].month, kw["until"].day)
        until_tz = tz.UTC if tzinfo is not None else None
        kd = _to(D.weekdays, std.datetime, std.date, kw, tzinfo, until_tz)
        dresult = _run_bounded(lambda: D.rrule(**kd))
        if dresult == "slow":
            slow += 1
            continue
        drule, dres, derr = dresult
        ans = {"res": dres, "err": derr, "rule": drule}
        if derr is None:
            ans["str"] = str(drule)
            ans["back"] = _run(lambda: D.rrulestr(str(drule)))[1:]
            if dres:
                k = rnd.randrange(len(dres))
                pick = dres[k]
                ans["pick"] = k
                for inc in (False, True):
                    ans["before", inc] = drule.before(pick, inc=inc)
                    ans["xafter", inc] = list(drule.xafter(pick, count=3, inc=inc))
                    ans["between", inc] = drule.between(dres[0], pick, inc=inc)
        cases.append((kw, tzinfo, until_tz, ans))
    _REFERENCE[seed] = cases, slow
    return cases, slow


@pytest.mark.parametrize("seed", range(4))
def test_random_rules(backend, seed):
    cases, slow = _reference(seed)
    assert slow < N_RULES // 4 * 15 // 100, slow  # about 7-12 % in practice
    checked = 0
    for kw, tzinfo, until_tz, ans in cases:
        ka = _to(A.weekdays, backend.datetime, backend.date, kw, tzinfo, until_tz)
        arule, ares, aerr = _run(lambda: A.rrule(**ka))
        derr = ans["err"]
        if derr is IndexError and aerr is None and _far_nth(kw):
            # dateutil indexes past its weekday mask for an nth weekday that cannot fall in
            # the period (FR(+20) in a month); the port treats it as no match (README).
            continue
        assert aerr == derr, (kw, aerr, derr)
        if derr is not None:
            continue
        checked += 1
        assert _fields(ares) == _fields(ans["res"]), kw
        for x in ares:
            assert type(x) is backend.datetime and x.tzinfo is tzinfo
        if kw["dtstart"].year >= 1000 and kw["until"].year >= 1000:
            # dateutil's strftime("%Y") does not pad years < 1000 on Linux; the port does.
            assert str(arule) == ans["str"], kw
        if tzinfo is None and kw["dtstart"].year >= 1000:
            # rrulestr drops time zones in str(), as dateutil does (its issue #637)
            _, back, err = _run(lambda: A.rrulestr(str(arule)))
            dback, derr2 = ans["back"]
            assert err == derr2, kw
            if err is None:
                assert _fields(back) == _fields(dback), kw
        if "pick" in ans:
            # Queries around a random occurrence.
            apick = ares[ans["pick"]]
            for inc in (False, True):
                b = ans["before", inc]
                ab = arule.before(apick, inc=inc)
                assert _fields([ab] if ab else []) == _fields([b] if b else []), kw
                got = list(arule.xafter(apick, count=3, inc=inc))
                assert _fields(got) == _fields(ans["xafter", inc]), kw
                got = arule.between(ares[0], apick, inc=inc)
                assert _fields(got) == _fields(ans["between", inc]), kw
            assert (apick in arule) is True
    assert checked > N_RULES // 4 // 2, checked


def test_random_rulesets(backend):
    rnd = random.Random(99)
    for _ in range(200):
        start = std.datetime(rnd.randint(1995, 2030), rnd.randint(1, 12), rnd.randint(1, 28), 9)
        dset, aset = D.rruleset(), A.rruleset(cache=rnd.random() < 0.5)
        for _ in range(rnd.randint(1, 3)):
            kw = {
                "freq": rnd.choice((1, 2, 3)),
                "interval": rnd.randint(1, 4),
                "count": rnd.randint(1, 15),
                "dtstart": start + std.timedelta(days=rnd.randint(0, 20)),
            }
            if rnd.random() < 0.5:
                kw["byweekday"] = [rnd.randint(0, 6)]
            target = rnd.choice(("rrule", "exrule")) if rnd.random() < 0.3 else "rrule"
            getattr(dset, target)(D.rrule(**_to(D.weekdays, std.datetime, std.date, kw)))
            getattr(aset, target)(A.rrule(**_to(A.weekdays, backend.datetime, backend.date, kw)))
        for _ in range(rnd.randint(0, 4)):
            d = start + std.timedelta(days=rnd.randint(0, 60))
            target = rnd.choice(("rdate", "exdate"))
            getattr(dset, target)(d)
            getattr(aset, target)(backend.datetime(d.year, d.month, d.day, d.hour))
        expected = _fields(list(dset))
        assert _fields(list(aset)) == expected
        assert _fields(list(aset)) == expected  # again (from the cache, if enabled)
        assert aset.count() == len(expected)
        if expected:
            assert _fields([aset[-1]]) == expected[-1:]
            assert _fields(aset[1:5:2]) == expected[1:5:2]


def test_rrulestr_random_strings(backend):  # noqa: ARG001 - backend sets the result classes
    """Hand-picked iCalendar texts, parsed by both."""
    texts = [
        "DTSTART:19970902T090000\nRRULE:FREQ=MONTHLY;COUNT=10;BYDAY=1FR",
        "DTSTART:19970902T090000\nRRULE:FREQ=YEARLY;UNTIL=20000131T140000Z;BYMONTH=1;BYDAY=SU,MO",
        "DTSTART;TZID=America/New_York:19970902T090000\n"
        "RRULE:FREQ=WEEKLY;INTERVAL=2;WKST=SU;BYDAY=TU,TH;COUNT=8\n"
        "EXDATE;TZID=America/New_York:19970904T090000,19970916T090000",
        "DTSTART:19970902T090000\nRRULE:FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-2;COUNT=6\n"
        "RDATE:19971225T090000\nEXRULE:FREQ=MONTHLY;BYMONTHDAY=30;COUNT=2",
        "RRULE:FREQ=DAILY;COUNT=3",
        "DTSTART:20240101\nRRULE:FREQ=YEARLY;BYEASTER=-2,0;COUNT=4",
        "DTSTART:19970902T090000\nRRULE:FREQ=HOURLY;INTERVAL=3;UNTIL=19970902T170000",
        "DTSTART:19970902T090000\nRRULE:FREQ=YEARLY;BYWEEKNO=20;BYDAY=MO;COUNT=3;WKST=TU",
        "DTSTART:19970902T090000\n RRULE:FREQ=YEARLY;COUNT=2\n",
        "DTSTART:19970902T090000\r\nRRULE:FREQ=MONTHLY;BYMONTHDAY=-3;COUN\r\n T=4",
    ]
    for text in texts:
        for kwargs in ({}, {"unfold": True}, {"forceset": True}, {"compatible": True}):
            if "\r" in text and not kwargs.get("unfold") and not kwargs.get("compatible"):
                continue
            kw_d = dict(kwargs)
            if "TZID" in text:
                kw_d["tzids"] = {"America/New_York": tz.gettz("America/New_York")}
            _, dres, derr = _run(lambda: D.rrulestr(text, **kw_d))
            _, ares, aerr = _run(lambda: A.rrulestr(text, **kw_d))
            assert aerr == derr, (text, kwargs)
            if derr is None:
                assert _fields(ares) == _fields(dres), (text, kwargs)
                assert [_off(x) for x in ares] == [_off(x) for x in dres]


def test_dateutil_tz_objects_too():
    """dateutil's own tz objects work as rrule time zones (stdlib backend)."""
    nyc = dtz.gettz("America/New_York")
    start = std.datetime(2026, 3, 1, 2, 30, tzinfo=nyc)
    a = list(A.rrule(A.DAILY, count=10, dtstart=start))
    d = list(D.rrule(D.DAILY, count=10, dtstart=start))
    assert a == d


def _off(dt):
    off = dt.utcoffset()
    return None if off is None else off.total_seconds()


@pytest.mark.parametrize("first", [6, 2])
def test_default_wkst_follows_calendar(first):
    """On CPython, wkst=None is calendar.firstweekday(), as in dateutil."""
    import calendar  # noqa: PLC0415

    saved = calendar.firstweekday()
    calendar.setfirstweekday(first)
    try:
        for kw in (
            {"freq": A.WEEKLY, "interval": 2, "byweekday": (A.MO, A.SU)},
            {"freq": A.YEARLY, "byweekno": (1, 52, -1), "byweekday": A.SU},
        ):
            start = std.datetime(2026, 12, 25, 9)
            a = A.rrule(dtstart=start, count=12, **kw)
            d = D.rrule(dtstart=start, count=12, **{k: _du(v) for k, v in kw.items()})
            assert list(a) == list(d) and str(a) == str(d)
            assert "WKST=" + ("MO", "TU", "WE", "TH", "FR", "SA", "SU")[first] in str(a)
    finally:
        calendar.setfirstweekday(saved)


def _du(value):
    """dateutil's equivalent of a weekday argument (other values unchanged)."""
    if isinstance(value, tuple):
        return tuple(_du(v) for v in value)
    if isinstance(value, A.weekday):
        return D.weekday(value.weekday, value.n)
    return value
