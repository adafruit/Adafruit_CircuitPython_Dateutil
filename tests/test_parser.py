# SPDX-FileCopyrightText: 2017- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""Tests for ``adafruit_dateutil.parser`` (isoparse / isoparser).

The vectors are dateutil's ``tests/test_isoparser.py`` (python-dateutil 3.0.0), run on both
datetime backends; then random strings, valid and broken, are compared with the real
``dateutil.parser.isoparse``.
"""

import datetime
import io
import itertools
import random

import pytest
from dateutil import parser as du_parser
from dateutil import tz as du_tz

from adafruit_dateutil import tz
from adafruit_dateutil.parser import isoparse, isoparser


def _fields(dt):
    """Comparable fields of a date/time/datetime from either library, offset in seconds."""
    out = []
    for name in ("year", "month", "day", "hour", "minute", "second", "microsecond"):
        if hasattr(dt, name):
            out.append(getattr(dt, name))
    tzi = getattr(dt, "tzinfo", None)
    if tzi is not None:
        off = tzi.utcoffset(None)
        out.append(off.days * 86400 + off.seconds)
    return tuple(out)


def _std(dt, backend):
    """Expected value (a stdlib datetime/date/time) rebuilt in ``backend``."""
    if isinstance(dt, datetime.datetime):
        tzi = _tz(dt.tzinfo)
        return backend.datetime(
            dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond, tzi
        )
    if isinstance(dt, datetime.date):
        return backend.date(dt.year, dt.month, dt.day)
    return backend.time(dt.hour, dt.minute, dt.second, dt.microsecond, _tz(dt.tzinfo))


def _tz(tzi):
    if tzi is None:
        return None
    if isinstance(tzi, du_tz.tzutc):
        return tz.UTC
    return tz.tzoffset(tzi.tzname(None), tzi.utcoffset(None))


def _offset(h, m):
    m_td = (-1 if h < 0 else 1) * m
    return du_tz.tzoffset(None, datetime.timedelta(hours=h, minutes=m_td))


def _tzoffsets(limited):
    out = []
    if not limited:
        hm_out_h = [(h, 0) for h in (-23, -5, 0, 5, 23)]
        out.extend([(_offset(*hm), f"{hm[0]:+03d}") for hm in hm_out_h])
        hm_out = [*hm_out_h, (-12, 15), (11, 30), (10, 2), (5, 15), (-5, 30)]
    else:
        hm_out = [(-5, -0)]
    fmts = ["{:+03d}:{:02d}", "{:+03d}{:02d}"]
    out += [(_offset(*hm), fmt.format(*hm)) for hm in hm_out for fmt in fmts]
    out.append((du_tz.UTC, "Z"))
    out.append((None, ""))
    return out


FULL_TZOFFSETS = _tzoffsets(False)
TZOFFSETS = _tzoffsets(True)


def _check(dtstr, expected, backend, parse=isoparse):
    got = parse(dtstr)
    exp = _std(expected, backend)
    assert type(got) is type(exp)
    assert _fields(got) == _fields(exp), dtstr


def _cases_dates():
    dates = [datetime.datetime(1996, 1, 1), datetime.datetime(2017, 1, 1)]
    for dt in dates:
        yield dt.strftime("%Y"), dt
    dates += [datetime.datetime(2000, 2, 1), datetime.datetime(2017, 4, 1)]
    for dt in dates:
        yield dt.strftime("%Y-%m"), dt
    dates += [datetime.datetime(2016, 2, 29), datetime.datetime(2018, 3, 15)]
    for dt in dates:
        for fmt in ("%Y%m%d", "%Y-%m-%d"):
            yield dt.strftime(fmt), dt


def _date_and_time(dt, date_fmt, time_fmt, tzoffset, precision=None):
    tzi, offset_str = tzoffset
    dt = dt.replace(tzinfo=tzi)
    dtstr = dt.strftime(date_fmt + "T" + time_fmt)
    if precision is not None and precision != 6:
        dtstr = dtstr[: -(6 - precision)]
    return dtstr + offset_str, dt


def _cases_datetimes():  # noqa: PLR0912 - one generator per dateutil test group
    ymd = ("%Y%m%d", "%Y-%m-%d")
    for dt in [
        datetime.datetime(1998, 4, 16, 12),
        datetime.datetime(2019, 11, 18, 23),
        datetime.datetime(2014, 12, 16, 4),
    ]:
        for date_fmt, tzo in itertools.product(ymd, TZOFFSETS):
            yield _date_and_time(dt, date_fmt, "%H", tzo)
    dt = datetime.datetime(2012, 1, 6, 9, 37)
    for date_fmt, time_fmt, tzo in itertools.product(ymd, ("%H%M", "%H:%M"), TZOFFSETS):
        yield _date_and_time(dt, date_fmt, time_fmt, tzo)
    hms = ("%H%M%S", "%H:%M:%S")
    for dt in [
        datetime.datetime(2003, 9, 2, 22, 14, 2),
        datetime.datetime(2003, 8, 8, 14, 9, 14),
        datetime.datetime(2003, 4, 7, 6, 14, 59),
    ]:
        for date_fmt, time_fmt, tzo in itertools.product(ymd, hms, TZOFFSETS):
            yield _date_and_time(dt, date_fmt, time_fmt, tzo)
    base = datetime.datetime(2017, 11, 27, 6, 14, 30, 123456)
    for date_fmt, time_fmt, tzo, precision in itertools.product(
        ymd, [x + sep + "%f" for x in hms for sep in ".,"], TZOFFSETS, range(3, 7)
    ):
        dt = base.replace(microsecond=int(round(base.microsecond, precision - 6)))
        yield _date_and_time(dt, date_fmt, time_fmt, tzo, precision)
    for tzo in FULL_TZOFFSETS:
        yield _date_and_time(base, "%Y-%m-%d", "%H:%M:%S.%f", tzo)
    for s in ("2018-07-03T14:07:00.123456000001", "2018-07-03T14:07:00.123456999999"):
        yield s, datetime.datetime(2018, 7, 3, 14, 7, 0, 123456)
    for s in (
        "2014-04-11T00", "2014-04-10T24", "2014-04-11T00:00", "2014-04-10T24:00",
        "2014-04-11T00:00:00", "2014-04-10T24:00:00", "2014-04-11T00:00:00.000",
        "2014-04-10T24:00:00.000", "2014-04-11T00:00:00.000000", "2014-04-10T24:00:00.000000",
    ):  # fmt: skip
        yield s, datetime.datetime(2014, 4, 11)
    for datestr, sep in itertools.product(("2014-01-01", "20140101"), " aT_-"):
        yield datestr + sep + "14:33:09", datetime.datetime(2014, 1, 1, 14, 33, 9)
    for (y, w), exp in [
        ((2017, 10), datetime.datetime(2017, 3, 6)),
        ((2020, 1), datetime.datetime(2019, 12, 30)),
        ((2004, 53), datetime.datetime(2004, 12, 27)),
    ]:
        for fmt in ("{:04d}-W{:02d}", "{:04d}W{:02d}"):
            yield fmt.format(y, w), exp
    for (y, w, d), exp in [
        ((2016, 13, 7), datetime.datetime(2016, 4, 3)),
        ((2004, 53, 7), datetime.datetime(2005, 1, 2)),
        ((2009, 1, 2), datetime.datetime(2008, 12, 30)),
        ((2009, 53, 6), datetime.datetime(2010, 1, 2)),
    ]:
        for fmt in ("{:04d}-W{:02d}-{:d}", "{:04d}W{:02d}{:d}"):
            yield fmt.format(y, w, d), exp
    for (y, o), exp in [
        ((2004, 1), datetime.datetime(2004, 1, 1)),
        ((2016, 60), datetime.datetime(2016, 2, 29)),
        ((2017, 60), datetime.datetime(2017, 3, 1)),
        ((2016, 366), datetime.datetime(2016, 12, 31)),
        ((2017, 365), datetime.datetime(2017, 12, 31)),
    ]:
        for fmt in ("{:04d}-{:03d}", "{:04d}{:03d}"):
            yield fmt.format(y, o), exp
    utc = du_tz.UTC
    for s, exp in [
        (b"2014", datetime.datetime(2014, 1, 1)),
        (b"20140204", datetime.datetime(2014, 2, 4)),
        (b"2014-02-04", datetime.datetime(2014, 2, 4)),
        (b"2014-02-04T12", datetime.datetime(2014, 2, 4, 12)),
        (b"2014-02-04T12:30", datetime.datetime(2014, 2, 4, 12, 30)),
        (b"2014-02-04T12:30:15", datetime.datetime(2014, 2, 4, 12, 30, 15)),
        (b"2014-02-04T12:30:15.224", datetime.datetime(2014, 2, 4, 12, 30, 15, 224000)),
        (b"20140204T123015.224", datetime.datetime(2014, 2, 4, 12, 30, 15, 224000)),
        (b"2014-02-04T12:30:15.224Z", datetime.datetime(2014, 2, 4, 12, 30, 15, 224000, utc)),
        (b"2014-02-04T12:30:15.224z", datetime.datetime(2014, 2, 4, 12, 30, 15, 224000, utc)),
        (
            b"2014-02-04T12:30:15.224+05:00",
            datetime.datetime(2014, 2, 4, 12, 30, 15, 224000, _offset(5, 0)),
        ),
    ]:
        yield s, exp


CASES = list(_cases_dates()) + list(_cases_datetimes())


def test_isoparse_vectors(backend):
    assert len(CASES) > 250
    for dtstr, expected in CASES:
        _check(dtstr, expected, backend)
        if isinstance(dtstr, str):
            _check(io.StringIO(dtstr), expected, backend)  # streams are read


ISO_RAISES = [
    "201", "2012-0425", "201204-25", "20120425T0120:00", "20120425T01:2000", "14:3015",
    "20120425T012500-334", "2001-1", "2012-04-9", "201204", "20120411T03:30+",
    "20120411T03:30+1234567", "20120411T03:30-25:40", "2012-1a", "20120411T03:30+00:60",
    "20120411T03:30+00:61", "20120411T033030.123456012:00", "2012-W00", "2012-W55",
    "2012-W01-0", "2012-W01-8", "2013-000", "2013-366", "2013366", "2014-03-12Т" + "12:30:14",
    "2014-04-21T24:00:01", "2014_W01-1", "2014W01-1", "2014-W011",
    "20200728121240", "202007281212", "2014-02-04T12:3", "2014-02-04T12:30:1", "2014W1",
    "2014-02-04T12:30+05:3", "2014-02-04T12:30+05030",
]  # fmt: skip


@pytest.mark.parametrize("isostr", ISO_RAISES)
def test_iso_raises(isostr, backend):
    with pytest.raises(ValueError):
        isoparse(isostr)


def test_sep(backend):
    for sep_act, valid_sep in (("T", "C"), ("C", "T")):
        with pytest.raises(ValueError):
            isoparser(sep=valid_sep).isoparse("2012-04-25" + sep_act + "01:25:00")
    for sep in ("  ", "9", "\U0001f35b"):
        with pytest.raises(ValueError):
            isoparser(sep=sep)
    _check(
        "2012-04-25T01:25:00",
        datetime.datetime(2012, 4, 25, 1, 25),
        backend,
        isoparser(sep="T").isoparse,
    )


@pytest.mark.parametrize("tzoffset", FULL_TZOFFSETS)
def test_parse_tzstr(tzoffset, backend):
    tzi, s = tzoffset
    if not s:
        return
    got = isoparser().parse_tzstr(s)
    assert got.utcoffset(None) == backend.timedelta(seconds=tzi.utcoffset(None).total_seconds())
    if tzi.utcoffset(None):
        assert type(got).__name__ == type(tzi).__name__


@pytest.mark.parametrize("zero_as_utc", [True, False])
def test_parse_tzstr_zero_as_utc(zero_as_utc):
    for s in ("-00:00", "+00:00", "+00", "-00", "+0000", "-0000"):
        tzi = isoparser().parse_tzstr(s, zero_as_utc=zero_as_utc)
        assert tzi == tz.UTC
        assert (type(tzi) is tz.tzutc) == zero_as_utc


def test_parse_tzstr_fails():
    for s in ("00:00", "05:00", "_00:00", "+25:00", "00:0000", "+05:3", "+05030"):
        with pytest.raises(ValueError):
            isoparser().parse_tzstr(s)


def test_parse_isodate(backend):
    examples = [(datetime.date(y, m, 1), "%Y-%m") for y, m in ((1999, 12), (2016, 2), (1000, 11))]
    examples += [
        (d, fmt)
        for d in (
            datetime.date(1969, 12, 31),
            datetime.date(1900, 1, 1),
            datetime.date(2016, 2, 29),
            datetime.date(2017, 11, 14),
        )
        for fmt in ("%Y%m%d", "%Y-%m-%d")
    ]
    for d, fmt in examples:
        s = d.strftime(fmt)
        for arg in (s, s.encode("ascii")):
            _check(arg, d, backend, isoparser().parse_isodate)


@pytest.mark.parametrize(
    "isostr",
    ["243", "2014-0423", "201404-23", "2014日03月14", "2013-02-29", "2014/12/03",
     "2014-04-19T", "201202"],
)  # fmt: skip
def test_isodate_raises(isostr, backend):
    with pytest.raises(ValueError):
        isoparser().parse_isodate(isostr)


def test_parse_isodate_error_text():
    with pytest.raises(ValueError) as excinfo:
        isoparser().parse_isodate("2014-0423")
    assert str(excinfo.value) == "String contains unknown ISO components: '2014-0423'"


def _time_examples():
    outputs = [
        list(itertools.product([datetime.time(0), datetime.time(8), datetime.time(22)], ["%H"])),
        list(
            itertools.product(
                [datetime.time(0, 0), datetime.time(0, 30), datetime.time(8, 47)]
                + [datetime.time(16, 1)],
                ["%H%M", "%H:%M"],
            )
        ),
        list(
            itertools.product(
                [datetime.time(0, 0, 0), datetime.time(0, 15, 30), datetime.time(8, 2, 16)]
                + [datetime.time(12, 0), datetime.time(16, 2), datetime.time(20, 45)],
                ["%H%M%S", "%H:%M:%S"],
            )
        ),
        list(
            itertools.product(
                [datetime.time(0, 0, 0, 0), datetime.time(4, 15, 3, 247993)]
                + [datetime.time(14, 21, 59, 948730), datetime.time(23, 59, 59, 999999)],
                ["%H%M%S.%f", "%H:%M:%S.%f"],
            )
        ),
    ]
    naive = list(itertools.chain.from_iterable(x[0:2] for x in outputs))
    aware = [
        (t.replace(tzinfo=tzi), fmt + off_str)
        for (t, fmt), (tzi, off_str) in itertools.product(naive, TZOFFSETS)
    ]
    return list(itertools.chain.from_iterable(outputs)) + aware


def test_isotime(backend):
    for time_val, fmt in _time_examples():
        s = time_val.strftime(fmt)
        for arg in (s, s.encode("ascii")):
            _check(arg, time_val, backend, isoparser().parse_isotime)
    for s in ("24:00", "2400", "24:00:00", "240000", "24:00:00.000", "24:00:00,000",
              "24:00:00.000000", "24:00:00,000000"):  # fmt: skip
        _check(s, datetime.time(0), backend, isoparser().parse_isotime)


@pytest.mark.parametrize(
    "isostr",
    ["3", "14時30分15秒", "14_30_15", "1430:15", "25", "25:15", "14:60",
     "14:59:61", "14:30:15.34468305:00", "14:30:15+", "14:30:15+1234567", "14:59:59+25:00",
     "14:59:59+12:62", "14:59:30_344583", "24:01", "24:00:01", "24:00:00.001",
     "24:00:00.000001"],
)  # fmt: skip
def test_isotime_raises(isostr, backend):
    with pytest.raises(ValueError):
        isoparser().parse_isotime(isostr)


# ---- random strings against the real dateutil --------------------------------------------


def _random_iso(r):
    d = datetime.date.fromordinal(r.randint(1, 3652059))
    y = "%04d" % d.year
    sep = r.choice(("-", ""))
    k = r.randint(0, 9)
    if k == 0:
        s = y
    elif k == 1:
        s = y + "-%02d" % d.month
    elif k == 2:
        iy, iw, idw = d.isocalendar()
        s = "%04d%sW%02d" % (iy, sep, iw) + (("%s%d" % (sep, idw)) if r.random() < 0.6 else "")
    elif k == 3:
        s = y + sep + "%03d" % d.timetuple().tm_yday
    else:
        s = y + sep + "%02d" % d.month + sep + "%02d" % d.day
    if k > 1 and r.random() < 0.7:
        tsep = r.choice((":", ""))
        h = r.choice((r.randint(0, 23), 24))
        t = "%02d" % h
        n = r.randint(0, 3)
        if n >= 1:
            t += tsep + "%02d" % (r.randint(0, 59) if h < 24 else 0)
        if n >= 2:
            t += tsep + "%02d" % (r.randint(0, 59) if h < 24 else 0)
        if n >= 3:
            t += r.choice(".,") + "".join(r.choice("0123456789") for _ in range(r.randint(1, 9)))
        if r.random() < 0.5:
            t += r.choice(
                ("Z", "z", "+%02d" % r.randint(0, 23), "-%02d:%02d" % (r.randint(0, 23), 30))
                + ("+%02d%02d" % (r.randint(0, 23), r.randint(0, 59)),)
            )
        s += r.choice("T T ") + t
    if r.random() < 0.3:  # break it
        i = r.randint(0, len(s))
        s = s[:i] + r.choice("0123456789-:T.,+Z WXx_") * r.randint(0, 2) + s[i + 1 :]
    return s


@pytest.mark.parametrize("seed", range(4))
def test_random_against_dateutil(seed, backend):
    r = random.Random(seed)
    agree_ok = agree_err = 0
    for _ in range(3000):
        s = _random_iso(r)
        try:
            exp = du_parser.isoparse(s)
        except (ValueError, OverflowError):
            exp = None
        try:
            got = isoparse(s)
        except (ValueError, OverflowError):
            got = None
        # dateutil reads fields with int(), which also takes spaces, signs and "_" ("3 " ->
        # 3, "-1" in "--1:30"); this port wants digits only, so such strings may differ.
        quirk = any(c in s for c in " +_") or "--" in s
        if (exp is None) != (got is None):
            assert quirk, (s, exp, got)
        elif exp is None:
            agree_err += 1
        elif _fields(got) != _fields(_std(exp, backend)):
            assert quirk, (s, exp, got)
        else:
            agree_ok += 1
    assert agree_ok > 1000 and agree_err > 300
