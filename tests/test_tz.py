# SPDX-FileCopyrightText: 2017- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""Tests for ``adafruit_dateutil.tz`` against python-dateutil 3.0.0 and ``zoneinfo``.

The TZ-string vectors (EXTREME_TZSTRS, INVALID_TZSTRS, near-min/max-year, DST-all-year and
day-of-year cases) come from dateutil's ``tests/test_tzfile.py``.

The full sweep of every zone is ``tools/check_zones.py``; here one zone per distinct rule is
checked, skipping the (zone, year) pairs in ``zone_exceptions.json`` (zones whose law changed,
so their zoneinfo file disagrees with their current rule; regenerate with
``tools/check_zones.py 2024 2040 --json tests/zone_exceptions.json``).
"""

import datetime
import json
import os
import random

import pytest
import tzref
from dateutil import tz as du_tz
from dateutil.tz import _tzfile as du_tzfile

from adafruit_dateutil import tz

HERE = os.path.dirname(os.path.abspath(__file__))
H = 3600

with open(tz._zones_path()) as _f:
    ZONES = [line.split() for line in _f if line.strip()]
with open(os.path.join(HERE, "zone_exceptions.json")) as _f:
    _EXC = json.load(_f)
EXC_YEARS = _EXC["years"]
EXCEPTIONS = {k: set(v) for k, v in _EXC["differ"].items()}


def _representatives():
    """One zone per distinct rule: the first that agrees with its file in every year."""
    reps = {}
    for name, rule in ZONES:
        if rule not in reps or (reps[rule] in EXCEPTIONS and name not in EXCEPTIONS):
            reps[rule] = name
    return sorted(reps.values())


# ---- parsing ------------------------------------------------------------------------------


def test_zones_file():
    names = [n for n, _ in ZONES]
    assert names == sorted(names)
    assert len(names) == len(set(names)) > 450
    assert len({r for _, r in ZONES}) > 80
    assert "America/New_York" in names and "posixrules" not in names


@pytest.mark.parametrize("rule", sorted({r for _, r in ZONES}))
def test_every_zone_rule_parses_like_tzfile(rule):
    ours = tz.tzstr(rule)
    ref = du_tzfile._parse_tz_str(rule)
    if isinstance(ref, du_tzfile._ttinfo):
        assert not ours.hasdst
        assert (ours._std_abbr, ours._std_offset) == (ref.tzname, ref.utcoff.total_seconds())
    else:
        assert ours.hasdst
        for mine, theirs in (
            ((ours._std_abbr, ours._std_offset), ref.std),
            (
                (ours._dst_abbr, ours._dst_offset),
                ref.dst,
            ),
        ):
            assert mine == (theirs.tzname, theirs.utcoff.total_seconds())


# Vectors from dateutil tests/test_tzfile.py
EXTREME_TZSTRS = [
    "AAA24", "AAA+24", "AAA-24",
    "AAA24BBB,J60/2,J300/2", "AAA+24BBB,J60/2,J300/2", "AAA-24BBB,J60/2,J300/2",
    "AAA4BBB24,J60/2,J300/2", "AAA4BBB+24,J60/2,J300/2", "AAA4BBB-24,J60/2,J300/2",
    "AAA4:00BBB,J60/2,J300/2", "AAA4:59BBB,J60/2,J300/2",
    "AAA4BBB5:00,J60/2,J300/2", "AAA4BBB5:59,J60/2,J300/2",
    "AAA4:00:00BBB,J60/2,J300/2", "AAA4:00:59BBB,J60/2,J300/2",
    "AAA4BBB5:00:00,J60/2,J300/2", "AAA4BBB5:00:59,J60/2,J300/2",
    "AAA24:59:59BBB5,J60/2,J300/2", "AAA-24:59:59BBB5,J60/2,J300/2",
    "AAA4BBB24:59:59,J60/2,J300/2", "AAA4BBB-24:59:59,J60/2,J300/2",
    "AAA4BBB,M12.1.1/2,M1.1.1/2", "AAA4BBB,M1.1.1/2,M12.1.1/2",
    "AAA4BBB,M1.5.1/2,M1.1.1/2", "AAA4BBB,M1.1.1/2,M1.5.1/2",
    "AAA4BBB,M1.1.6/2,M2.1.1/2", "AAA4BBB,M1.1.1/2,M2.1.6/2",
    "AAA4BBB,0/2,20/2", "AAA4BBB,0/2,0/14", "AAA4BBB,20/2,365/2", "AAA4BBB,365/2,365/14",
    "AAA4BBB,J1/2,J20/2", "AAA4BBB,J1/2,J1/14", "AAA4BBB,J20/2,J365/2", "AAA4BBB,J365/2,J365/14",
    "AAA4BBB,J001/2,J065/2", "AAA4BBB,001/2,065/2",
    "AAA4BBB,J60/167,J300/2", "AAA4BBB,J60/+167,J300/2", "AAA4BBB,J60/-167,J300/2",
    "AAA4BBB,J60/2,J300/167", "AAA4BBB,J60/2,J300/+167", "AAA4BBB,J60/2,J300/-167",
    "AAA4BBB,J60/2:00,J300/2", "AAA4BBB,J60/2:59,J300/2",
    "AAA4BBB,J60/2,J300/2:00", "AAA4BBB,J60/2,J300/2:59",
    "AAA4BBB,J60/2:00:00,J300/2", "AAA4BBB,J60/2:00:59,J300/2",
    "AAA4BBB,J60/2,J300/2:00:00", "AAA4BBB,J60/2,J300/2:00:59",
    "AAA4BBB,J60/167:59:59,J300/2", "AAA4BBB,J60/-167:59:59,J300/2",
    "AAA4BBB,J60/2,J300/167:59:59", "AAA4BBB,J60/2,J300/-167:59:59",
]  # fmt: skip

# dateutil's invalid list, minus "PST8PDT" (a DST name without rules gets dateutil.tzstr's
# default rules here, as in dateutil.tzstr) and the deprecated-format cases.
INVALID_TZSTRS = [
    "AAA", "A", "AA", "B", "+11", "GMT,M3.2.0/2,M11.1.0/3",
    "EST5,M3.2.0,M11.1.0", "<+04>-4,J60,J300", "AAA3,0/0,J365/25",
    "GMT0+11,M3.2.0/2,M11.1.0/3", "AB C3", " A B 3", "AAA4BB B,J60/2,J300/2",
    "<>5", "AAA4<>,M3.2.0/2,M11.1.0/3", "PST8PDT,M3.2.0/2",
    "AAA168", "AAA+168", "AAA-168", "AAA168BBB,J60/2,J300/2", "AAA+168BBB,J60/2,J300/2",
    "AAA-168BBB,J60/2,J300/2", "AAA4BBB168,J60/2,J300/2", "AAA4BBB+168,J60/2,J300/2",
    "AAA4BBB-168,J60/2,J300/2",
    "AAA4:0BBB,J60/2,J300/2", "AAA4:100BBB,J60/2,J300/2", "AAA4BBB5:0,J60/2,J300/2",
    "AAA4BBB5:100,J60/2,J300/2", "AAA4:00:0BBB,J60/2,J300/2", "AAA4:00:100BBB,J60/2,J300/2",
    "AAA4BBB5:00:0,J60/2,J300/2", "AAA4BBB5:00:100,J60/2,J300/2",
    "AAA4BBB,M1443339,M11.1.0/3", "AAA4BBB,M3.2.0/2,0349309483959c", "AAA4BBB,,J300/2",
    "AAA4BBB,z,J300/2", "AAA4BBB,J60/2,", "AAA4BBB,J60/2,z",
    "AAA4BBB,M13.1.1/2,M1.1.1/2", "AAA4BBB,M1.1.1/2,M13.1.1/2", "AAA4BBB,M0.1.1/2,M1.1.1/2",
    "AAA4BBB,M1.1.1/2,M0.1.1/2", "AAA4BBB,M1.6.1/2,M1.1.1/2", "AAA4BBB,M1.1.1/2,M1.6.1/2",
    "AAA4BBB,M1.1.7/2,M2.1.1/2", "AAA4BBB,M1.1.1/2,M2.1.7/2",
    "AAA4BBB,M3.2X0,M11.1.0", "AAA4BBB,M3.2.0,M11.1X0", "AAA4BBB,M3.2-0,M11.1.0/3",
    "AAA4BBB,M3.2.0/2,M11.1:0",
    "AAA4BBB,-1/2,20/2", "AAA4BBB,1/2,-1/2", "AAA4BBB,367,20/2", "AAA4BBB,1/2,367/2",
    "AAA4BBB,J0/2,J20/2", "AAA4BBB,J20/2,J366/2",
    "AAA4BBB,J1_0,J300/2", "AAA4BBB,J60/2,J30_0/2", "AAA4BBB,1_0,J300/2", "AAA4BBB,J+1,J300/2",
    "AAA4BBB,J 1,J300/2", "AAA4BBB, 1,J300/2", "AAA4BBB,J0001,J300/2", "AAA4BBB,0001,J300/2",
    "AAA4BBB,J60/2/3,J300/2", "AAA4BBB,J60/2,J300/2/3",
    "AAA4BBB,J60/168,J300/2", "AAA4BBB,J60/+168,J300/2", "AAA4BBB,J60/-168,J300/2",
    "AAA4BBB,J60/2,J300/168", "AAA4BBB,J60/2,J300/+168", "AAA4BBB,J60/2,J300/-168",
    "AAA4BBB,J60/2:0,J300/2", "AAA4BBB,J60/2:100,J300/2", "AAA4BBB,J60/2,J300/2:0",
    "AAA4BBB,J60/2,J300/2:100", "AAA4BBB,J60/2:00:0,J300/2", "AAA4BBB,J60/2:00:100,J300/2",
    "AAA4BBB,J60/2,J300/2:00:0", "AAA4BBB,J60/2,J300/2:00:100",
    "ABÀC3", "AAA4BBB,J١,J300/2", "",
    # dateutil's deprecated non-POSIX format is not supported
    "EST5EDT,4,0,6,7200,10,0,26,7200,3600",
]  # fmt: skip


@pytest.mark.parametrize("s", EXTREME_TZSTRS)
def test_extreme_tzstr(s):
    ours = tz.tzstr(s)
    du = tzref.rule_refs(s)[0] if "," in s else du_tz.tzstr(s)
    for month in (1, 3, 7, 12):
        for day in (1, 15):
            dt = datetime.datetime(2026, month, day, 12)  # naive: offsets can reach 24 h
            assert (ours.utcoffset(dt), ours.tzname(dt)) == (du.utcoffset(dt), du.tzname(dt))
    assert repr(ours) == "tzstr(%r)" % s


@pytest.mark.parametrize("s", INVALID_TZSTRS)
def test_invalid_tzstr(s):
    with pytest.raises(ValueError, match="unknown string format"):
        tz.tzstr(s)


def test_tzstr_lenient_forms_like_dateutil():
    # A DST name without rules: dateutil's default April/October rules
    for s in ("EST5EDT", "EST5EDT4", "EST05:00EDT", "EST-0500EDT"):
        ours, ref = tz.tzstr(s), du_tz.tzstr(s)
        for year in (2006, 2026):
            assert ours.transitions(year) == ref.transitions(year), s
            for dt in tzref.dense_points([datetime.datetime(year, 6, 1)], hours=24 * 200):
                if dt.hour % 7:
                    continue
                w = dt.replace(tzinfo=ours), dt.replace(tzinfo=ref)
                assert w[0].utcoffset() == w[1].utcoffset(), (s, dt)
    # GMT+3 is 3 hours ahead unless posix_offset; the DST offset is not flipped
    assert tz.tzstr("GMT+3").utcoffset(None) == datetime.timedelta(hours=3)
    assert tz.tzstr("UTC-3").utcoffset(None) == datetime.timedelta(hours=-3)
    assert tz.tzstr("GMT+3", posix_offset=True).utcoffset(None) == datetime.timedelta(hours=-3)
    assert tz.tzstr("EST-0500").utcoffset(None) == du_tz.tzstr("EST-0500").utcoffset(None)


# ---- behaviour against the references --------------------------------------------------


@pytest.mark.parametrize("zone", _representatives())
def test_zone_against_zoneinfo_files(zone):
    """Hourly within 48 h of every offset change in 2024-2040, plus noon daily, against the
    zone's file read by dateutil's tzfile and by zoneinfo."""
    import zoneinfo  # noqa: PLC0415

    ours = tz.gettz(zone)
    zi = zoneinfo.ZoneInfo(zone)
    refs = [("tzfile", du_tz.gettz(zone)), ("zoneinfo", zi)]
    skip = EXCEPTIONS.get(zone, set())
    y0, y1 = EXC_YEARS
    start, end = datetime.datetime(y0, 1, 1), datetime.datetime(y1 + 1, 1, 1)
    changes = set(tzref.utc_changes(zi, start, end)) | set(tzref.utc_changes(ours, start, end))
    pts = [p for p in tzref.dense_points(sorted(changes)) if p.year not in skip]
    bad = tzref.compare_points(ours, refs, pts, check_dst=zone not in EXCEPTIONS)
    assert not bad, bad[:3]
    t = start + datetime.timedelta(hours=12)
    while t < end:
        if t.year not in skip:
            mine = ours.fromutc(t.replace(tzinfo=ours)).utcoffset()
            assert mine == t.replace(tzinfo=datetime.timezone.utc).astimezone(zi).utcoffset(), t
        t += datetime.timedelta(days=3)


def _random_rule(r):
    def off(maxh, base=0):
        s = base + r.randint(-maxh * H, maxh * H)
        s -= s % r.choice((H, 1800, 900, 60, 1))
        a = abs(s)
        out = "%s%d" % ("-" if s < 0 else "", a // H)
        if a % H:
            out += ":%02d" % (a // 60 % 60)
            if a % 60:
                out += ":%02d" % (a % 60)
        return out, s

    def when():
        k = r.randint(0, 2)
        if k == 0:
            d = "M%d.%d.%d" % (r.randint(1, 12), r.randint(1, 5), r.randint(0, 6))
        elif k == 1:
            d = "J%d" % r.randint(1, 365)
        else:
            d = "%d" % r.randint(0, 365)
        if r.random() < 0.7:
            d += "/" + off(r.choice((3, 24, 167)))[0]
        return d

    std, secs = off(14)
    dst = "" if r.random() < 0.5 else off(3, secs)[0]
    return "AAA%sBBB%s,%s,%s" % (std, dst, when(), when())


@pytest.mark.parametrize("seed", range(8))
def test_random_rules_against_tzfile(seed):
    """Random rules (all date forms, times to +-167 h, negative DST, years 1..9999) against
    dateutil's tzfile reading a TZif file that holds only the rule. (zoneinfo is not used:
    CPython 3.13's counts ``n`` days from 1, and differs on some rules near the new year.)"""
    r = random.Random(seed)
    lo, hi = datetime.datetime(1, 1, 3), datetime.datetime(9999, 12, 29)
    for k in range(25):
        rule = _random_rule(r)
        ours, du = tz.tzstr(rule), tzref.rule_refs(rule)[0]
        for y in (r.randint(1900, 2100), (1, 9999)[k % 2] if k % 5 == 0 else r.randint(2, 9998)):
            s = max(lo, datetime.datetime(y, 1, 1))
            e = min(hi, datetime.datetime(y + 1, 1, 1)) if y < 9999 else hi
            pts = tzref.dense_points(tzref.utc_changes(du, s, e), hours=30)
            pts += [s + datetime.timedelta(minutes=r.randint(0, 520000)) for _ in range(20)]
            pts = [p.replace(second=0) for p in pts if lo <= p <= hi]
            bad = tzref.compare_points(ours, [("tzfile", du)], pts)
            assert not bad, (rule, y, bad[:2])


def _near_min_and_max_year_cases():
    est, edt, std, dst = -5 * H, -4 * H, 0, H
    for dt in [
        datetime.datetime(1, 1, 1, 0, 30),
        datetime.datetime(1, 1, 1, 12),
        datetime.datetime(1, 1, 5, 12),
        datetime.datetime(9999, 12, 28, 6, 55),
        datetime.datetime(9999, 12, 31, 12),
        datetime.datetime(9999, 12, 31, 23, 30),
    ]:
        yield "EST5EDT,M3.2.0,M11.1.0", dt, est
        yield "<+00>0<+01>,0/0,J365/25", dt, dst
        yield "EST5EDT,0/0,J365/25", dt, edt
    for dt, offset in [
        (datetime.datetime(1, 1, 1, 12), dst),
        (datetime.datetime(9999, 4, 10, 12), std),
        (datetime.datetime(9999, 12, 30, 12), std),
        (datetime.datetime(9999, 12, 31, 12), dst),
        (datetime.datetime(9999, 12, 31, 23, 30), dst),
    ]:
        yield "STD0DST,J1/-24,J100/0", dt, offset


@pytest.mark.parametrize("rule, dt, offset", list(_near_min_and_max_year_cases()))
def test_tzstr_near_min_and_max_year(rule, dt, offset, backend):
    zone = tz.tzstr(rule)
    dt = backend.datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute)
    for fold in (0, 1):
        wall = dt.replace(tzinfo=zone, fold=fold)
        assert wall.utcoffset() == backend.timedelta(seconds=offset)
    try:
        dt_utc = (dt - backend.timedelta(seconds=offset)).replace(tzinfo=tz.UTC)
    except (OverflowError, ValueError):
        return
    local = tz.convert(dt_utc, zone)
    assert local.replace(tzinfo=None) == dt
    assert local.utcoffset() == backend.timedelta(seconds=offset)


@pytest.mark.parametrize(
    "rule", ["<+00>0<+01>,J1/0,J365/25", "XXX-2<+01>-1,J1/0,J365/23", "<+00>0<+01>,0/0,J365/25"]
)
def test_tzstr_dst_all_year(rule):
    zone = tz.tzstr(rule)
    for year in (2023, 2024, 2100):
        dt = datetime.datetime(year, 12, 31, 12)
        for _ in range(48):
            for fold in (0, 1):
                wall = dt.replace(tzinfo=zone, fold=fold)
                assert wall.utcoffset() == datetime.timedelta(hours=1), wall
                assert tz.datetime_exists(wall) and not tz.datetime_ambiguous(wall)
            dt += datetime.timedelta(hours=1)


@pytest.mark.parametrize(
    "rule, std_dts, dst_dts",
    [
        ("STD0DST-1,10/0,J100/0", [(2021, 1, 10)], [(2021, 1, 11)]),
        ("STD0DST-1,59/0,300/0", [(2024, 2, 28), (2023, 2, 28)], [(2024, 2, 29), (2023, 3, 1)]),
        ("STD0DST-1,J59/0,J300/0", [(2024, 2, 27), (2023, 2, 27)], [(2024, 2, 28), (2023, 2, 28)]),
        ("STD0DST-1,J60/0,J300/0", [(2024, 2, 29), (2023, 2, 28)], [(2024, 3, 1), (2023, 3, 1)]),
    ],
)
def test_tzstr_day_of_year_rules(rule, std_dts, dst_dts, backend):
    zone = tz.tzstr(rule)
    for dts, name in ((std_dts, "STD"), (dst_dts, "DST")):
        for ymd in dts:
            dt = backend.datetime(*ymd, 12, tzinfo=zone)
            assert zone.tzname(dt) == name
            utc = backend.datetime(*ymd, 12, tzinfo=tz.UTC)
            local = tz.convert(utc, zone)
            assert zone.tzname(local) == name


@pytest.mark.parametrize("rule", sorted({r for _, r in ZONES if "<" not in r and "," in r}))
def test_against_dateutil_tzstr(rule):
    """Where dateutil.tzstr accepts a zone rule, it agrees except for a wall time inside a
    DST gap with fold=0 (dateutil.tzstr gives the offset after the gap, PEP 495 the one
    before), and the transition dates match."""
    ours, ref = tz.tzstr(rule), du_tz.tzstr(rule)
    diff = ours._dst_diff
    if not (diff > 0 and 0 <= ours._start[4] < 24 * H and 0 <= ours._end[4] - diff < 24 * H):
        # dateutil.tzstr bugs: it adds the time before the weekday jump, so times outside
        # 0..24 h (after taking the DST change off the end) pick the wrong day, and it never
        # finds an ambiguous time with negative DST. The zone files agree with us here.
        pytest.skip("dateutil.tzstr mishandles this rule")
    for year in (2026, 2027, 2040):
        assert ours.transitions(year) == ref.transitions(year)
        for trans in ref.transitions(year):
            for k in range(-30, 30):
                wall = trans + datetime.timedelta(minutes=30 * k)
                for fold in (0, 1):
                    m, r = wall.replace(tzinfo=ours, fold=fold), wall.replace(tzinfo=ref, fold=fold)
                    if fold == 0 and not tz.datetime_exists(m):
                        # dateutil.tzstr ignores fold in a gap; ours follows it
                        assert r.utcoffset() == tz.enfold(m).utcoffset() != m.utcoffset()
                        continue
                    got = (m.utcoffset(), m.dst(), m.tzname())
                    assert got == (r.utcoffset(), r.dst(), r.tzname())
                    assert ours.is_ambiguous(wall) == ref.is_ambiguous(wall)
                u = wall.replace(tzinfo=datetime.timezone.utc)
                a, b = u.astimezone(ours), u.astimezone(ref)
                assert (a.replace(tzinfo=None), a.fold) == (b.replace(tzinfo=None), b.fold)


# ---- API details ---------------------------------------------------------------------------


def test_utc_and_tzoffset(backend):
    td = backend.timedelta
    dt = backend.datetime(2027, 3, 14, 12)
    assert tz.UTC.utcoffset(dt) == td(0) and isinstance(tz.UTC.utcoffset(dt), td)
    assert tz.UTC.dst(dt) == td(0) and tz.UTC.tzname(dt) == "UTC"
    assert repr(tz.UTC) == repr(tz.tzutc()) == "tzutc()"
    assert tz.tzutc() == tz.UTC == tz.tzoffset("X", 0) == tz.tzoffset(None, td(0))
    assert tz.UTC != tz.tzoffset(None, 60) and tz.UTC != tz.tzstr("UTC0")
    assert not tz.UTC.is_ambiguous(dt)
    off = tz.tzoffset("EST", -18000)
    assert repr(off) == "tzoffset('EST', -18000)" == repr(du_tz.tzoffset("EST", -18000))
    assert repr(tz.tzoffset(None, td(hours=5, minutes=30))) == "tzoffset(None, 19800)"
    assert off.utcoffset(dt) == td(hours=-5) and isinstance(off.utcoffset(dt), td)
    assert off.dst(dt) == td(0) and off.tzname(dt) == "EST" and not off.is_ambiguous(dt)
    assert off == tz.tzoffset("other", -18000) and off != tz.tzoffset("EST", -18001)
    aware = dt.replace(tzinfo=off)
    assert off.fromutc(aware) == backend.datetime(2027, 3, 14, 7, tzinfo=off)
    with pytest.raises(ValueError):
        off.fromutc(dt)
    with pytest.raises(TypeError):
        off.fromutc(backend.date(2027, 1, 1))
    with pytest.raises(ValueError):
        tz.UTC.fromutc(aware)
    assert tz.UTC.fromutc(dt.replace(tzinfo=tz.UTC)) == dt.replace(tzinfo=tz.UTC)
    if backend.__name__ == "datetime":
        with pytest.raises(TypeError):
            hash(tz.UTC)


def test_tzstr_api(backend):
    ny = tz.tzstr("EST5EDT,M3.2.0,M11.1.0")
    assert ny == tz.tzstr("EST5EDT,M3.2.0/2,M11.1.0/2:00") and ny != tz.tzstr("EST5")
    assert ny != tz.UTC and ny.hasdst and not tz.tzstr("JST-9").hasdst
    assert ny.utcoffset(None) is None and ny.dst(None) is None
    # As dateutil's tzstr: without a datetime, tzname() is the standard-time name.
    assert ny.tzname(None) == "EST" == du_tz.tzstr("EST5EDT,M3.2.0,M11.1.0").tzname(None)
    jst = tz.tzstr("JST-9")
    assert jst.utcoffset(None) == backend.timedelta(hours=9) and jst.tzname(None) == "JST"
    assert jst.transitions(2027) is None and not jst.is_ambiguous(backend.datetime(2027, 1, 1))
    assert ny.transitions(2027) == (
        backend.datetime(2027, 3, 14, 2),
        backend.datetime(2027, 11, 7, 1),
    )
    td = backend.timedelta
    for args, off, name, dst in [
        ((2027, 3, 14, 1, 59), -5, "EST", 0),
        ((2027, 3, 14, 3, 0), -4, "EDT", 1),
        ((2027, 11, 7, 0, 59), -4, "EDT", 1),
        ((2027, 11, 7, 2, 0), -5, "EST", 0),
    ]:
        dt = backend.datetime(*args, tzinfo=ny)
        assert dt.utcoffset() == td(hours=off) and isinstance(dt.utcoffset(), td)
        assert ny.tzname(dt) == name and dt.dst() == td(hours=dst)
    amb = backend.datetime(2027, 11, 7, 1, 30, tzinfo=ny)
    assert ny.is_ambiguous(amb) and tz.datetime_ambiguous(amb) and tz.datetime_exists(amb)
    assert amb.utcoffset() == td(hours=-4) and tz.enfold(amb).utcoffset() == td(hours=-5)
    gap = backend.datetime(2027, 3, 14, 2, 30, tzinfo=ny)
    assert not tz.datetime_exists(gap) and not ny.is_ambiguous(gap)
    assert gap.utcoffset() == td(hours=-5) and tz.enfold(gap).utcoffset() == td(hours=-4)
    resolved = tz.resolve_imaginary(gap)
    assert resolved.replace(tzinfo=None) == backend.datetime(2027, 3, 14, 3, 30)
    ok = backend.datetime(2027, 6, 1, tzinfo=ny)
    assert tz.resolve_imaginary(ok) is ok
    with pytest.raises(ValueError):
        tz.datetime_exists(backend.datetime(2027, 1, 1))
    with pytest.raises(ValueError):
        tz.datetime_ambiguous(backend.datetime(2027, 1, 1))


def test_fromutc_folds(backend):
    ny = tz.gettz("America/New_York")
    utc = backend.datetime(2027, 11, 7, 4, 30, tzinfo=tz.UTC)
    seen = []
    for _ in range(4):
        local = tz.convert(utc, ny)
        seen.append((local.hour, local.minute, local.fold, ny.tzname(local)))
        back = tz.convert(local, tz.UTC)
        assert back == utc and back.replace(tzinfo=None) == utc.replace(tzinfo=None)
        utc += backend.timedelta(minutes=30)
    assert seen == [(0, 30, 0, "EDT"), (1, 0, 0, "EDT"), (1, 30, 0, "EDT"), (1, 0, 1, "EST")]


def test_convert(backend):
    syd, ny = tz.gettz("Australia/Sydney"), tz.gettz("America/New_York")
    dt = backend.datetime(2027, 1, 15, 9, 30, tzinfo=syd)
    out = tz.convert(dt, ny)
    assert out.replace(tzinfo=None) == backend.datetime(2027, 1, 14, 17, 30)
    assert out == dt and out.tzinfo is ny and type(out) is backend.datetime
    assert tz.convert(dt, syd) is dt
    assert tz.convert(dt, tz.tzoffset(None, 3600)).hour == 23
    with pytest.raises(ValueError):
        tz.convert(backend.datetime(2027, 1, 1), ny)
    if backend.__name__ == "datetime":
        assert out == dt.astimezone(ny) and out.fold == dt.astimezone(ny).fold


def test_against_dateutil_helpers(backend):
    """datetime_exists / datetime_ambiguous / resolve_imaginary agree with dateutil's on the
    zone file, around London's and Lord Howe's (30-minute DST) transitions."""
    for zone in ("Europe/London", "Australia/Lord_Howe", "Europe/Dublin"):
        ours, ref = tz.gettz(zone), du_tz.gettz(zone)
        for year in (2026, 2031):
            for t in ours.transitions(year):
                trans = datetime.datetime(t.year, t.month, t.day, t.hour)
                for k in range(-8, 8):
                    w = trans + datetime.timedelta(minutes=15 * k)
                    m = backend.datetime(w.year, w.month, w.day, w.hour, w.minute, tzinfo=ours)
                    r = w.replace(tzinfo=ref)
                    assert tz.datetime_exists(m) == du_tz.datetime_exists(r), (zone, w)
                    assert tz.datetime_ambiguous(m) == du_tz.datetime_ambiguous(r), (zone, w)
                    ri, rr = tz.resolve_imaginary(m), du_tz.resolve_imaginary(r)
                    assert (ri.hour, ri.minute) == (rr.hour, rr.minute)


def test_gettz(monkeypatch, backend):
    ny = tz.gettz("America/New_York")
    assert ny.key == "America/New_York" and repr(ny) == "tzstr('EST5EDT,M3.2.0,M11.1.0')"
    assert tz.gettz("America/New_York") is ny and tz.gettz(":America/New_York") is ny
    assert tz.gettz("America/New York") == ny
    assert tz.gettz("Nowhere/Special") is None and tz.gettz("Americ") is None
    assert tz.gettz("America/New_Yor") is None and tz.gettz("x\x00") is None
    assert tz.gettz("UTC") is tz.UTC or tz.gettz("UTC").key == "UTC"
    assert tz.gettz("Etc/GMT+5").utcoffset(None) == backend.timedelta(hours=-5)
    rule = tz.gettz("CET-1CEST,M3.5.0,M10.5.0/3")
    assert rule == tz.gettz("Europe/Paris") and rule.key is None
    assert tz.gettz("NOTAZONE") is None and tz.gettz("ABC9XYZ,bad") is None
    assert "Europe/London" in tz.available_iana_timezones()
    monkeypatch.delenv("TZ", raising=False)
    assert tz.gettz() == tz.UTC == tz.tzlocal() and tz.gettz("") == tz.UTC
    monkeypatch.setenv("TZ", "Europe/London")
    assert tz.tzlocal() is tz.gettz("Europe/London") and tz.gettz() is tz.tzlocal()
    monkeypatch.setenv("TZ", "AEST-10AEDT,M10.1.0,M4.1.0/3")
    assert tz.tzlocal() == tz.gettz("Australia/Sydney")
    monkeypatch.setenv("TZ", "Not/AZone")
    with pytest.raises(ValueError):
        tz.tzlocal()
    # As dateutil, gettz() never raises: an unrecognised TZ gives None.
    assert tz.gettz() is None and tz.gettz("") is None and tz.gettz(":") is None
    monkeypatch.setenv("TZ", ":Europe/London")
    assert tz.gettz() is tz.gettz("Europe/London") is tz.tzlocal()
    monkeypatch.setenv("TZ", ":")
    assert tz.gettz() == tz.UTC == tz.tzlocal() and tz.gettz(":") == tz.UTC


def test_zone_links(monkeypatch):
    """Every name zoneinfo knows, backward-compatible links such as US/Eastern included."""
    import zoneinfo  # noqa: PLC0415

    names = tz.available_iana_timezones()
    assert names >= zoneinfo.available_timezones() - {"localtime"}
    ny = tz.gettz("America/New_York")
    for link in ("US/Eastern", "EST5EDT"):
        assert tz.gettz(link) == ny and tz.gettz(link).key == link
    assert tz.gettz("Asia/Calcutta") == tz.gettz("Asia/Kolkata")
    assert tz.gettz("Europe/Kiev") == tz.gettz("Europe/Kyiv")
    assert tz.gettz("EST").utcoffset(None) == datetime.timedelta(hours=-5)
    monkeypatch.setenv("TZ", "US/Pacific")
    assert tz.tzlocal() == tz.gettz("America/Los_Angeles") and tz.gettz() is tz.tzlocal()


def test_pickle_and_copy():
    """tz objects survive pickle and copy.deepcopy, alone and inside a datetime (CPython)."""
    import copy  # noqa: PLC0415
    import pickle  # noqa: PLC0415

    def roundtrips(obj):
        return [pickle.loads(pickle.dumps(obj, proto)) for proto in range(5)] + [
            copy.copy(obj),
            copy.deepcopy(obj),
        ]

    for obj in roundtrips(tz.UTC) + roundtrips(tz.tzutc()):
        assert obj is tz.UTC
    for zone in (
        tz.tzoffset("IST", 19800),
        tz.tzoffset(None, -3600.5),
        tz.tzstr("EST5EDT,M3.2.0,M11.1.0"),
        tz.tzstr("GMT+3"),
        tz.tzstr("GMT+3", posix_offset=True),
    ):
        for obj in roundtrips(zone):
            assert type(obj) is type(zone) and obj == zone and repr(obj) == repr(zone)
            assert obj.utcoffset(datetime.datetime(2027, 7, 1)) == zone.utcoffset(
                datetime.datetime(2027, 7, 1)
            )
    assert tz.tzstr("GMT+3").utcoffset(None) == datetime.timedelta(hours=3)
    for name in ("America/New_York", "US/Eastern"):
        zone = tz.gettz(name)
        for obj in roundtrips(zone):
            assert obj is zone and obj.key == name
    dt = datetime.datetime(2027, 11, 7, 1, 30, fold=1, tzinfo=tz.gettz("America/New_York"))
    # (datetime itself keeps ``fold`` only with pickle protocol 4 and later)
    copies = [pickle.loads(pickle.dumps(dt, p)) for p in range(4, pickle.HIGHEST_PROTOCOL + 1)]
    for obj in copies + [copy.copy(dt), copy.deepcopy(dt)]:
        assert obj == dt and obj.fold == 1 and obj.utcoffset() == datetime.timedelta(hours=-5)


def test_every_zone_name_found():
    for name, rule in ZONES:
        assert tz._zone_rule(name) == rule
