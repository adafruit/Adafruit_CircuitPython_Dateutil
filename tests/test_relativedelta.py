# SPDX-FileCopyrightText: 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: MIT
"""relativedelta against python-dateutil: seeded random differential tests plus fixed cases,
each run on the standard ``datetime`` and on ``adafruit_datetime``.

The reference always gets standard-library objects; ours gets the backend's objects; the
results are compared field by field (and by type: date stays date, datetime stays datetime).
"""

import datetime as std
import random

import pytest
from dateutil import relativedelta as ref_mod

from adafruit_dateutil import relativedelta as rd_mod

R = rd_mod.relativedelta
REF = ref_mod.relativedelta

FIELDS = (
    "years",
    "months",
    "days",
    "leapdays",
    "hours",
    "minutes",
    "seconds",
    "microseconds",
    "year",
    "month",
    "day",
    "hour",
    "minute",
    "second",
    "microsecond",
)


# --- helpers -----------------------------------------------------------------------------------
def to_backend(obj, mod):
    """A standard date/datetime/timedelta/timezone rebuilt with ``mod``'s classes."""
    if isinstance(obj, std.datetime):
        tz = to_backend(obj.tzinfo, mod) if obj.tzinfo is not None else None
        return mod.datetime(
            obj.year, obj.month, obj.day, obj.hour, obj.minute, obj.second, obj.microsecond, tz
        )
    if isinstance(obj, std.date):
        return mod.date(obj.year, obj.month, obj.day)
    if isinstance(obj, std.timedelta):
        return mod.timedelta(obj.days, obj.seconds, obj.microseconds)
    if isinstance(obj, std.timezone):
        return mod.timezone(to_backend(obj.utcoffset(None), mod))
    raise TypeError(obj)


def key(obj):
    """Comparable summary of a date/datetime result (or an exception kind)."""
    if isinstance(obj, BaseException):
        if isinstance(obj, OverflowError):
            return ("OverflowError",)
        if isinstance(obj, ValueError):
            return ("ValueError",)
        return ("error", type(obj).__name__)
    if hasattr(obj, "hour"):
        off = obj.utcoffset()
        off = None if off is None else (off.days, off.seconds)
        return (
            "datetime",
            obj.year,
            obj.month,
            obj.day,
            obj.hour,
            obj.minute,
            obj.second,
            obj.microsecond,
            off,
        )
    return ("date", obj.year, obj.month, obj.day)


def run(fn):
    try:
        return fn()
    except (ValueError, OverflowError, TypeError) as ex:
        return ex


def fields(r):
    wd = r.weekday
    return tuple(getattr(r, f) for f in FIELDS) + (
        None if wd is None else (wd.weekday, wd.n),
        r._has_time,
    )


def same_rd(ours, ref):
    assert type(ours) is R
    assert fields(ours) == fields(ref), (ours, ref)
    assert repr(ours) == repr(ref)
    assert hash(ours) == hash(ref)
    assert ours.weeks == ref.weeks


def random_kwargs(rng, floats=False):  # noqa: PLR0912 - one branch per field
    kw = {}

    def maybe(p=0.3):
        return rng.random() < p

    if maybe():
        kw["years"] = rng.randint(-40, 40)
    if maybe():
        kw["months"] = rng.randint(-40, 40)
    if maybe(0.2):
        kw["weeks"] = rng.randint(-60, 60)
    if maybe():
        kw["days"] = rng.randint(-800, 800)
    if maybe(0.1):
        kw["leapdays"] = rng.choice((-1, 1, 2))
    if maybe(0.2):
        kw["hours"] = rng.randint(-60, 60)
    if maybe(0.15):
        kw["minutes"] = rng.randint(-200, 200)
    if maybe(0.15):
        kw["seconds"] = rng.randint(-200000, 200000)
    if maybe(0.1):
        kw["microseconds"] = rng.randint(-3000000, 3000000)
    if floats:
        for f in ("days", "hours", "minutes", "seconds"):
            if maybe(0.4):
                kw[f] = round(rng.uniform(-50, 50), rng.choice((1, 2, 3, 6)))
    if maybe(0.15):
        kw["year"] = rng.randint(1, 9999)
    if maybe(0.25):
        kw["month"] = rng.randint(1, 12)
    if maybe(0.25):
        kw["day"] = rng.randint(1, 31)
    if maybe(0.3):
        wd = rng.randint(0, 6)
        if maybe(0.2):
            kw["weekday"] = wd
        else:
            n = rng.choice((None, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 0))
            kw["weekday"] = ("wd", wd, n)
    if maybe(0.05):
        kw["yearday"] = rng.randint(1, 366)
    elif maybe(0.05):
        kw["nlyearday"] = rng.randint(1, 365)
    if maybe(0.08):
        kw["hour"] = rng.randint(0, 23)
    if maybe(0.08):
        kw["minute"] = rng.randint(0, 59)
    if maybe(0.08):
        kw["second"] = rng.randint(0, 59)
    if maybe(0.05):
        kw["microsecond"] = rng.randint(0, 999999)
    return kw


def build(kw, mod):
    """Instantiate kwargs from random_kwargs() with ``mod`` (ours or dateutil's module)."""
    kw = dict(kw)
    wd = kw.get("weekday")
    if isinstance(wd, tuple):
        kw["weekday"] = mod.weekdays[wd[1]](wd[2])
    return mod.relativedelta(**kw)


def random_base(rng, std_only_date=None):
    y = rng.choice((rng.randint(1, 9999), rng.randint(1900, 2100), rng.randint(1, 3), 9999))
    m = rng.randint(1, 12)
    d = rng.randint(1, 31 if rng.random() < 0.3 else 28)
    d = min(d, (std.date(y, m % 12 + 1, 1) - std.timedelta(days=1)).day if m < 12 else 31)
    if std_only_date or (std_only_date is None and rng.random() < 0.5):
        return std.date(y, m, d)
    tz = None
    if rng.random() < 0.2:
        tz = std.timezone(std.timedelta(minutes=rng.randint(-14 * 60, 14 * 60)))
    return std.datetime(
        y,
        m,
        d,
        rng.randint(0, 23),
        rng.randint(0, 59),
        rng.randint(0, 59),
        rng.choice((0, rng.randint(0, 999999))),
        tz,
    )


# --- holidays (PLAN.md section 6.3), the reason this module exists ----------------------------
# name: (relativedelta keywords, dates in 2026 2027 2028)
HOLIDAYS = {
    "thanksgiving": ({"month": 11, "day": 1, "weekday": ("wd", 3, 4)}, "11-26 11-25 11-23"),
    "memorial": ({"month": 5, "day": 31, "weekday": ("wd", 0, -1)}, "05-25 05-31 05-29"),
    "election": ({"month": 11, "day": 2, "weekday": ("wd", 1, None)}, "11-03 11-02 11-07"),
    "mlk": ({"month": 1, "day": 1, "weekday": ("wd", 0, 3)}, "01-19 01-18 01-17"),
    "presidents": ({"month": 2, "day": 1, "weekday": ("wd", 0, 3)}, "02-16 02-15 02-21"),
    "labor": ({"month": 9, "day": 1, "weekday": ("wd", 0, 1)}, "09-07 09-06 09-04"),
    "columbus": ({"month": 10, "day": 1, "weekday": ("wd", 0, 2)}, "10-12 10-11 10-09"),
    "mothers": ({"month": 5, "day": 1, "weekday": ("wd", 6, 2)}, "05-10 05-09 05-14"),
    "fathers": ({"month": 6, "day": 1, "weekday": ("wd", 6, 3)}, "06-21 06-20 06-18"),
}


@pytest.mark.parametrize("name", sorted(HOLIDAYS))
def test_holidays(backend, name):
    """Published US dates (OPM federal holidays, and the usual Mother's/Father's Day)."""
    kw, want = HOLIDAYS[name]
    for year, md in zip((2026, 2027, 2028), want.split()):
        iso = f"{year}-{md}"
        d = backend.date(year, 1, 1)
        got = build(kw, rd_mod) + d  # rd + d: the order that works on every build
        assert type(got) is backend.date
        assert got.isoformat() == iso
        assert (d + build(kw, rd_mod)).isoformat() == iso
        ref = build(kw, ref_mod) + std.date(year, 1, 1)
        assert ref.isoformat() == iso


# --- constructor and relativedelta-only operations ---------------------------------------------
def test_constructor_and_ops_random():
    rng = random.Random(20261208)
    for _ in range(4000):
        kw = random_kwargs(rng, floats=rng.random() < 0.2)
        kw2 = random_kwargs(rng)
        a, ra = build(kw, rd_mod), build(kw, ref_mod)
        b, rb = build(kw2, rd_mod), build(kw2, ref_mod)
        same_rd(a, ra)
        same_rd(a + b, ra + rb)
        same_rd(a - b, ra - rb)
        same_rd(-a, -ra)
        same_rd(abs(a), abs(ra))
        n = rng.choice((0, 1, -1, 2, 3, -7))
        same_rd(a * n, ra * n)
        same_rd(n * a, n * ra)
        f = rng.choice((0.5, 1.5, -2.25))
        same_rd(a * f, ra * f)
        same_rd(a / 2, ra / 2)
        same_rd(a.normalized(), ra.normalized())
        assert bool(a) == bool(ra)
        assert (a == b) == (ra == rb)
        assert (a != b) == (ra != rb)
        assert a == build(kw, rd_mod)
        w = rng.randint(-10, 10)
        a.weeks = w
        ra.weeks = w
        same_rd(a, ra)


@pytest.mark.parametrize(
    "kw",
    [
        {},
        {"years": 1.0, "months": 2.0},
        {"days": 1.5, "hours": 2},
        {"hours": 25},
        {"seconds": -3601},
        {"microseconds": 10**7},
        {"months": 13},
        {"months": -25},
        {"yearday": 60},
        {"yearday": 59},
        {"yearday": 366},
        {"yearday": -5},
        {"nlyearday": 60},
        {"nlyearday": 365},
        {"weekday": 4},
        {"weekday": rd_mod.FR(-2)},
        {"days": 1234567},
        {"days": 0.1},
        {"leapdays": 1, "day": 3},
        {"hour": 0},
        {"year": 0, "month": 0, "day": 0},
    ],
)
def test_constructor_fixed(kw):
    ours = R(**kw)
    kw_ref = dict(kw)
    if isinstance(kw.get("weekday"), rd_mod.weekdays[0].__class__):
        kw_ref["weekday"] = ref_mod.weekdays[kw["weekday"].weekday](kw["weekday"].n)
    same_rd(ours, REF(**kw_ref))


@pytest.mark.parametrize("kw", [{"years": 1.5}, {"months": 0.5}])
def test_non_integer_years_months(kw):
    with pytest.raises(ValueError, match="Non-integer years and months"):
        R(**kw)
    with pytest.raises(ValueError, match="Non-integer years and months"):
        REF(**kw)


@pytest.mark.parametrize("yday", [367, 400])
def test_bad_yearday(yday):
    with pytest.raises(ValueError, match="invalid year day"):
        R(yearday=yday)
    with pytest.raises(ValueError, match="invalid year day"):
        REF(yearday=yday)


@pytest.mark.parametrize(
    ("year", "yday", "md"),
    [(2028, 366, (12, 31)), (2028, 365, (12, 30)), (2027, 366, (12, 31)), (2027, 365, (12, 31))],
)
def test_yearday_end_of_year(backend, year, yday, md):
    got = backend.date(year, 1, 1) + R(yearday=yday)
    assert (got.month, got.day) == md


def test_weekday_exports():
    assert [repr(w) for w in rd_mod.weekdays] == [repr(w) for w in ref_mod.weekdays]
    assert (rd_mod.MO, rd_mod.SU) == (rd_mod.weekdays[0], rd_mod.weekdays[6])
    assert sorted(rd_mod.__all__) == sorted(ref_mod.__all__)
    assert repr(rd_mod.TH(+4)) == "TH(+4)"


def test_eq_other_types():
    assert (R(days=1) == 1) is False
    assert R(days=1) != "x"
    assert R(weekday=rd_mod.MO) == R(weekday=rd_mod.MO(1))
    assert R(weekday=rd_mod.MO) != R(weekday=rd_mod.MO(2))
    assert R(weekday=rd_mod.MO) != R()


def test_unsupported_operands(backend):
    with pytest.raises(TypeError):
        R(days=1) + 1
    with pytest.raises(TypeError):
        R(days=1) - backend.date(2026, 1, 1)
    with pytest.raises(TypeError):
        R(days=1) * None
    with pytest.raises(TypeError):
        R(backend.date(2026, 1, 1), 5)


# --- applying to dates and datetimes -----------------------------------------------------------
@pytest.mark.parametrize("floats", [False, True])
def test_apply_random(backend, floats):
    rng = random.Random(1208 + floats)
    n_checked = 0
    for _ in range(6000):
        kw = random_kwargs(rng, floats=floats)
        base = random_base(rng)
        ours_rd, ref_rd = build(kw, rd_mod), build(kw, ref_mod)
        b = to_backend(base, backend)
        want = run(lambda: ref_rd + base)  # noqa: B023 - called immediately
        for got in (
            run(lambda: ours_rd + b),  # noqa: B023
            run(lambda: b + ours_rd),  # noqa: B023
            run(lambda: ours_rd.__radd__(b)),  # noqa: B023
        ):
            assert key(got) == key(want), (kw, base)
            if not isinstance(got, BaseException):
                assert type(got) is (
                    backend.datetime if key(got)[0] == "datetime" else backend.date
                )
        want = run(lambda: base - ref_rd)  # noqa: B023
        got = run(lambda: b - ours_rd)  # noqa: B023
        assert key(got) == key(want), ("sub", kw, base)
        if not isinstance(want, BaseException):
            n_checked += 1
            if getattr(base, "tzinfo", None) is not None and hasattr(got, "tzinfo"):
                assert got.tzinfo is b.tzinfo
    assert n_checked > 4000


def test_apply_timedelta(backend):
    rng = random.Random(7)
    for _ in range(1000):
        kw = random_kwargs(rng)
        td = std.timedelta(
            days=rng.randint(-100, 100),
            seconds=rng.randint(0, 86399),
            microseconds=rng.randint(0, 999999),
        )
        same_rd(build(kw, rd_mod) + to_backend(td, backend), build(kw, ref_mod) + td)


@pytest.mark.parametrize(
    "base, kw",
    [
        ((2027, 1, 31), {"months": 1}),
        ((2028, 1, 31), {"months": 1}),
        ((2028, 2, 29), {"years": 1}),
        ((2028, 2, 29), {"years": -4}),
        ((2027, 3, 31), {"months": -1}),
        ((2027, 12, 31), {"months": 2}),
        ((2027, 1, 1), {"yearday": 60}),
        ((2028, 1, 1), {"yearday": 60}),
        ((2028, 1, 1), {"nlyearday": 60}),
        ((2028, 1, 1), {"yearday": 366}),
        ((2027, 1, 1), {"yearday": 366}),
        ((2027, 6, 15), {"day": 31, "weekday": ("wd", 4, -1)}),
        ((2027, 6, 15), {"weekday": ("wd", 2, -3)}),
        ((2027, 6, 16), {"weekday": ("wd", 2, -1)}),
        ((2027, 6, 16), {"weekday": ("wd", 2, 1)}),
        ((2027, 6, 16), {"weekday": ("wd", 2, 0)}),
        ((2028, 3, 1), {"leapdays": 1}),
        ((2028, 2, 28), {"leapdays": 1}),
        ((9999, 12, 31), {"days": 1}),
        ((9999, 12, 25), {"weekday": ("wd", 6, 2)}),
        ((1, 1, 1), {"days": -1}),
        ((1, 1, 1), {"weekday": ("wd", 6, -1)}),
        ((1, 1, 1), {"years": -1}),
        ((9999, 1, 1), {"years": 1}),
        ((2027, 1, 1), {"month": 13}),
        ((2027, 1, 1), {"day": -1}),
        ((2027, 1, 1), {"hour": 24}),
        ((2027, 1, 1), {"hours": 1}),
        ((2027, 1, 1), {"days": 1.5}),
        ((2027, 1, 1), {"days": -1.5}),
        ((2027, 1, 1), {"days": -0.0000001}),
        ((2027, 1, 1), {"year": 0}),
        ((2027, 1, 1), {"month": 0, "day": 0}),
    ],
)
def test_apply_fixed(backend, base, kw):
    for base_obj in (std.date(*base), std.datetime(*base, 13, 37, 5, 123456)):
        want = run(lambda: build(kw, ref_mod) + base_obj)  # noqa: B023
        got = run(lambda: build(kw, rd_mod) + to_backend(base_obj, backend))  # noqa: B023
        assert key(got) == key(want), (base_obj, kw, got, want)


def test_docstring_example(backend):
    dt = backend.datetime(2018, 4, 9, 13, 37, 0)
    got = R(hours=25, day=1, weekday=rd_mod.MO(1)) + dt
    assert key(got) == key(std.datetime(2018, 4, 2, 14, 37))


# --- the relativedelta(dt1, dt2) difference form -----------------------------------------------
def test_diff_random(backend):
    rng = random.Random(81208)
    for i in range(4000):
        kind = i % 4  # date-date, datetime-datetime, date-datetime, datetime-date
        a = random_base(rng, std_only_date=kind in (0, 2))
        b = random_base(rng, std_only_date=kind in (0, 3))
        if kind == 1 and rng.random() < 0.5:
            # aware pairs need both aware: give both the same or different fixed offsets
            tz1 = std.timezone(std.timedelta(hours=rng.randint(-12, 12)))
            tz2 = tz1 if rng.random() < 0.5 else std.timezone(std.timedelta(minutes=-90))
            a, b = a.replace(tzinfo=tz1), b.replace(tzinfo=tz2)
        elif isinstance(a, std.datetime) and isinstance(b, std.datetime):
            a, b = a.replace(tzinfo=None), b.replace(tzinfo=None)
        if kind in (2, 3):
            a = a.replace(tzinfo=None) if isinstance(a, std.datetime) else a
            b = b.replace(tzinfo=None) if isinstance(b, std.datetime) else b
        want = run(lambda: REF(a, b))  # noqa: B023
        got = run(lambda: R(to_backend(a, backend), to_backend(b, backend)))  # noqa: B023
        if isinstance(want, BaseException):
            assert key(got) == key(want), (a, b, want)
            continue
        same_rd(got, want)
        # and the round trip: b + (a - b) == a
        back = run(lambda: got + to_backend(b, backend))  # noqa: B023
        ref_back = run(lambda: want + b)  # noqa: B023
        assert key(back) == key(ref_back)


@pytest.mark.parametrize(
    "a, b",
    [
        ((2027, 3, 14), (2025, 1, 31)),
        ((2025, 1, 31), (2027, 3, 14)),
        ((2028, 2, 29), (2027, 2, 28)),
        ((2027, 2, 28), (2028, 2, 29)),
        ((2027, 3, 31), (2027, 2, 28)),
        ((2027, 3, 1), (2027, 1, 31)),
        ((2026, 12, 8), (2026, 12, 8)),
        ((9999, 12, 31), (1, 1, 1)),
    ],
)
def test_diff_fixed(backend, a, b):
    same_rd(R(backend.date(*a), backend.date(*b)), REF(std.date(*a), std.date(*b)))
    same_rd(
        R(backend.datetime(*a, 23, 59, 59, 999999), backend.date(*b)),
        REF(std.datetime(*a, 23, 59, 59, 999999), std.date(*b)),
    )
