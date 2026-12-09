# SPDX-FileCopyrightText: 2003-2011 Gustavo Niemeyer
# SPDX-FileCopyrightText: 2012-2014 Tomi Pieviläinen
# SPDX-FileCopyrightText: 2014-2016 Yaron de Leeuw
# SPDX-FileCopyrightText: 2015- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""
`adafruit_dateutil.tz`
================================================================================

Time zones: ``tzinfo`` classes for UTC, fixed offsets and POSIX ``TZ`` rules
(``"EST5EDT,M3.2.0,M11.1.0"``), the IANA names that map onto those rules
(:func:`gettz` ``("America/New_York")``), and helpers for daylight-saving edge cases.

Port of ``dateutil/tz/tz.py`` and of the TZ-string engine in ``dateutil/tz/_tzfile.py``
from python-dateutil 3.0.0. The classes work with ``adafruit_datetime`` and standard
``datetime`` objects alike.

Differences from dateutil:

* :class:`tzstr` accepts every POSIX TZ string, including ``<+03>-3`` style quoted names and
  transition times from -167 to +167 hours, which ``dateutil.tz.tzstr`` refuses. It answers
  like dateutil's ``tzfile`` (and the standard ``zoneinfo``) does for a zone's TZ string,
  following PEP 495: a wall time in a DST gap gets the offset from *before* the transition
  when ``fold=0`` (``dateutil.tz.tzstr`` gives the one after). It does not accept dateutil's
  deprecated ``EST5EDT,4,0,6,7200,10,0,26,7200,3600`` form, nor malformed strings that
  ``dateutil.tz.tzstr`` lets through (``M13.1.0``, a name without an offset).
* :func:`gettz` reads the rule for an IANA name from ``zones.txt`` next to this module, so a
  zone always follows its *current* rule: times before the zone's last change of law can be
  wrong. ``tzfile``, ``tzical``, ``tzwin`` and ``tzrange`` are not included.
* :func:`tzlocal` is a function: it reads the ``TZ`` setting (``settings.toml`` on
  CircuitPython) instead of the operating system's zone.
* ``tzutc()`` makes a new object each time (compare with ``==``, not ``is UTC``), and
  ``tzoffset``/``tzstr``/``gettz`` results are not cached weakly as in dateutil (``gettz``
  keeps every zone it has loaded).
* :func:`convert` stands in for ``dt.astimezone(tz)``, which ``adafruit_datetime`` lacks;
  likewise use ``dt.tzinfo.tzname(dt)`` for ``dt.tzname()``.
"""

import sys

from . import _common

__all__ = [
    "tzutc",
    "tzoffset",
    "tzstr",
    "tzlocal",
    "gettz",
    "enfold",
    "convert",
    "datetime_ambiguous",
    "datetime_exists",
    "resolve_imaginary",
    "available_iana_timezones",
    "UTC",
]

# A tzinfo must be an instance of the tzinfo class of the datetime library it is used with,
# so on CPython the classes derive from both the standard one and adafruit_datetime's.
if sys.implementation.name == "circuitpython":
    from adafruit_datetime import tzinfo as _tzbase
else:
    import datetime as _std

    try:
        import adafruit_datetime as _ada
    except ImportError:  # e.g. no `micropython` module for its const()
        _ada = None
    if _ada is None:
        _tzbase = _std.tzinfo
    else:

        class _tzbase(_std.tzinfo, _ada.tzinfo):
            pass


_DAYS_BEFORE_MONTH = (0, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
_MARGIN = 10 * 86400  # rules for the next/previous year matter this close to the new year


def _isleap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _days_before_year(year):
    y = year - 1
    return y * 365 + y // 4 - y // 100 + y // 400


def _year_secs(dt):
    """Seconds from January 1st 00:00 of ``dt.year`` to ``dt`` (whole seconds)."""
    m = dt.month
    days = _DAYS_BEFORE_MONTH[m] + (m > 2 and _isleap(dt.year)) + dt.day - 1
    return days * 86400 + dt.hour * 3600 + dt.minute * 60 + dt.second


def _shift(dt, secs, fold=0):
    """``dt`` moved by ``secs`` whole seconds, with ``fold`` set, keeping its type and tzinfo."""
    s = dt.hour * 3600 + dt.minute * 60 + dt.second + secs
    days, s = divmod(s, 86400)
    cls = type(dt)
    if days:
        d = cls.fromordinal(dt.toordinal() + days)
        y, m, day = d.year, d.month, d.day
    else:
        y, m, day = dt.year, dt.month, dt.day
    h, s = divmod(s, 3600)
    mi, s = divmod(s, 60)
    return cls(y, m, day, h, mi, s, dt.microsecond, dt.tzinfo, fold=fold)


def _check_fromutc(tz, dt):
    if not hasattr(dt, "hour"):
        raise TypeError("fromutc() requires a datetime argument")
    if dt.tzinfo is not tz:
        raise ValueError("dt.tzinfo is not self")


class _tzcommon(_tzbase):
    """Shared plumbing: offsets are kept as seconds and turned into ``timedelta`` objects of
    the datetime library being used (cached for the last library seen)."""

    _tdcache = None

    def _tds(self, dt):
        cache = self._tdcache
        key = _common._classes()[0] if dt is None else type(dt)
        if cache is None or cache[0] is not key:
            td = _common._timedelta_for(dt)
            cache = (key, tuple(td(seconds=s) for s in self._offsets()))
            self._tdcache = cache
        return cache[1]

    def __ne__(self, other):
        return not self == other


class tzutc(_tzcommon):
    """
    This is a tzinfo object that represents the UTC time zone.

    Unlike in dateutil, ``tzutc()`` is not a singleton: use the :data:`UTC` constant, and
    compare zones with ``==``.
    """

    @staticmethod
    def _offsets():
        return (0,)

    def utcoffset(self, dt):
        return self._tds(dt)[0]

    def dst(self, dt):
        return self._tds(dt)[0]

    def tzname(self, dt):  # noqa: PLR6301
        return "UTC"

    def is_ambiguous(self, dt):  # noqa: PLR6301
        """
        Whether or not the "wall time" of a given datetime is ambiguous in this
        zone.

        :param dt:
            A :py:class:`datetime.datetime`, naive or time zone aware.


        :return:
            Returns ``True`` if ambiguous, ``False`` otherwise.
        """
        return False

    def fromutc(self, dt):
        """
        Fast track version of fromutc() returns the original ``dt`` object for
        any valid :py:class:`datetime.datetime` object.
        """
        _check_fromutc(self, dt)
        return dt

    def __eq__(self, other):
        if isinstance(other, tzutc):
            return True
        if isinstance(other, tzoffset):
            return other._secs == 0
        return False

    __hash__ = None

    def __repr__(self):
        return "tzutc()"

    def __reduce__(self):  # noqa: PLR6301
        # Pickled and copied as the module's UTC constant (dateutil's tzutc is a singleton).
        return _utc, ()


#: Convenience constant providing a :class:`tzutc()` instance
UTC = tzutc()


def _utc():
    """:data:`UTC`, for unpickling."""
    return UTC


class tzoffset(_tzcommon):
    """
    A simple class for representing a fixed offset from UTC.

    :param name:
        The timezone name, to be returned when ``tzname()`` is called.
    :param offset:
        The time zone offset in seconds, or a ``timedelta`` (from either datetime library).
    """

    def __init__(self, name, offset):
        self._name = name
        try:
            offset = offset.total_seconds()  # allow a timedelta
        except AttributeError:
            pass
        if offset == int(offset):
            offset = int(offset)
        self._secs = offset

    def _offsets(self):
        return (self._secs, 0)

    def utcoffset(self, dt):
        return self._tds(dt)[0]

    def dst(self, dt):
        return self._tds(dt)[1]

    def tzname(self, dt):
        return self._name

    def fromutc(self, dt):
        """The local time for ``dt``, a datetime in UTC with this zone attached."""
        _check_fromutc(self, dt)
        return dt + self._tds(dt)[0]

    def is_ambiguous(self, dt):  # noqa: PLR6301
        """
        Whether or not the "wall time" of a given datetime is ambiguous in this
        zone.

        :param dt:
            A :py:class:`datetime.datetime`, naive or time zone aware.
        :return:
            Returns ``True`` if ambiguous, ``False`` otherwise.
        """
        return False

    def __eq__(self, other):
        if isinstance(other, tzoffset):
            return self._secs == other._secs
        if isinstance(other, tzutc):
            return self._secs == 0
        return False

    __hash__ = None

    def __repr__(self):
        return f"tzoffset({self._name!r}, {int(self._secs)})"

    def __reduce__(self):
        return type(self), (self._name, self._secs)


# ---- POSIX TZ strings --------------------------------------------------------------------


def _number(s, i, maxdigits):
    """Read 1..maxdigits ASCII digits at s[i]: (value, next index)."""
    j = i
    n = len(s)
    while j < n and j - i < maxdigits and "0" <= s[j] <= "9":
        j += 1
    if j == i:
        raise ValueError
    return int(s[i:j]), j


def _hms(s, i, maxhours, allow_hhmm=False):
    """Read ``[+|-]hh[:mm[:ss]]`` at s[i]: (sign, seconds, next index). ``allow_hhmm`` also
    takes dateutil's four-digit ``hhmm`` form."""
    sign = 1
    if i < len(s) and s[i] in "+-":
        sign = -1 if s[i] == "-" else 1
        i += 1
    start = i
    h, i = _number(s, i, 4 if allow_hhmm else 3)
    if i - start == 4:
        h, m = divmod(h, 100)
        if m > 59:
            raise ValueError
        return sign, h * 3600 + m * 60, i
    if h > maxhours:
        raise ValueError
    secs = h * 3600
    for mult in (60, 1):
        if i < len(s) and s[i] == ":":
            if i + 2 >= len(s) + 0 and len(s) - i - 1 < 2:
                raise ValueError
            if not ("0" <= s[i + 1] <= "9" and "0" <= s[i + 2] <= "9"):
                raise ValueError
            v = int(s[i + 1 : i + 3])
            if v > 59:
                raise ValueError
            secs += v * mult
            i += 3
        else:
            break
    return sign, secs, i


def _abbr(s, i):
    """Read a zone abbreviation at s[i]: (name, next index) or (None, i) if there is none."""
    n = len(s)
    if i < n and s[i] == "<":
        j = s.find(">", i + 1)
        if j <= i + 1:
            raise ValueError
        for c in s[i + 1 : j]:
            if not ("a" <= c <= "z" or "A" <= c <= "Z" or "0" <= c <= "9" or c in "+-"):
                raise ValueError
        return s[i + 1 : j], j + 1
    j = i
    while j < n and ("a" <= s[j] <= "z" or "A" <= s[j] <= "Z"):
        j += 1
    if j == i:
        return None, i
    return s[i:j], j


def _rule(s):
    """Parse ``Mm.w.d[/time]``, ``Jn[/time]`` or ``n[/time]`` into
    ``(kind, a, b, c, seconds)``: kind 0 = Mm.w.d, 1 = Jn, 2 = n."""
    i = 0
    if s[:1] == "M":
        vals = []
        i = 1
        for k, (lo, hi) in enumerate(((1, 12), (1, 5), (0, 6))):
            if k:
                if s[i : i + 1] != ".":
                    raise ValueError
                i += 1
            v, i = _number(s, i, 2 if k == 0 else 1)
            if not lo <= v <= hi:
                raise ValueError
            vals.append(v)
        kind = 0
    else:
        kind = 2
        if s[:1] == "J":
            kind = 1
            i = 1
        v, i = _number(s, i, 3)
        if not (kind == 1) <= v <= 365:
            raise ValueError
        vals = [v, 0, 0]
    secs = 7200
    if i < len(s):
        if s[i] != "/":
            raise ValueError
        sign, secs, i = _hms(s, i + 1, 167)
        secs *= sign
        if i != len(s):
            raise ValueError
    return (kind, vals[0], vals[1], vals[2], secs)


def _rule_day(rule, year):
    """Day of the year (0 = January 1st) that ``rule`` names in ``year``."""
    kind, a, b, c, _ = rule
    leap = _isleap(year)
    if kind == 1:  # Jn: 1-based, February 29th never counted
        d = a - 1
        return d + 1 if d >= 59 and leap else d
    if kind == 2:  # n: 0-based, February 29th counted
        return a
    first = _DAYS_BEFORE_MONTH[a] + (a > 2 and leap)
    wday = (_days_before_year(year) + first + 1) % 7  # weekday of the 1st, 0 = Sunday
    day = (c - wday) % 7 + (b - 1) * 7
    if b == 5:
        dim = 29 if a == 2 and leap else (0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[a]
        if day >= dim:
            day -= 7
    return first + day


# dateutil's defaults for a TZ string with a DST name but no rules: 2 AM on the first Sunday
# of April to 2 AM (DST) on the last Sunday of October.
_DEFAULT_START = (0, 4, 1, 0, 7200)
_DEFAULT_END = (0, 10, 5, 0, 7200)


class tzstr(_tzcommon):
    """
    A time zone given by a POSIX ``TZ`` string, as found at the end of every zoneinfo file
    (see the `GNU C Library: TZ Variable`_):

        ``std offset [dst [offset] [,start[/time],end[/time]]]``

    for example ``"EST5EDT,M3.2.0,M11.1.0"`` (New York), ``"<+1030>-10:30<+11>-11,M10.1.0,
    M4.1.0"`` (Lord Howe Island) or ``"<-03>3"`` (São Paulo). Names may be quoted in ``<>``;
    offsets are ``[+|-]hh[:mm[:ss]]`` west of UTC, so ``EST5`` is UTC-5; ``start`` and
    ``end`` are ``Mm.w.d`` (day ``d`` of week ``w`` of month ``m``; 0 = Sunday, week 5 = the
    last), ``Jn`` (1..365, February 29th not counted) or ``n`` (0..365, counted), each with
    an optional local time from -167 to +167 hours (default 02:00).

    As in dateutil, ``GMT+3`` and ``UTC+3`` mean three hours *ahead* of UTC unless
    ``posix_offset`` is true, and a DST name without rules (``"EST5EDT"``) gets the rules
    2 AM on the first Sunday in April to 2 AM on the last Sunday in October.

    :param s:
        The time zone string.

    :param posix_offset:
        Optional. If set to ``True``, interpret strings such as ``GMT+3`` or
        ``UTC+3`` as being 3 hours *behind* UTC rather than ahead, per the
        POSIX standard.

    .. _`GNU C Library: TZ Variable`:
        https://www.gnu.org/software/libc/manual/html_node/TZ-Variable.html
    """

    #: The zone's IANA name when it came from :func:`gettz`, else ``None``.
    key = None

    def __init__(self, s, posix_offset=False):  # noqa: PLR0912
        self._s = s
        self._posix_offset = posix_offset
        try:
            std, i = _abbr(s, 0)
            if std is None or i == len(s):
                raise ValueError
            sign, secs, i = _hms(s, i, 24, True)
            std_off = -sign * secs
            if std in {"GMT", "UTC"} and not posix_offset:
                std_off = -std_off
            dst, i = _abbr(s, i)
            dst_off = std_off
            start = end = None
            if dst is not None:
                dst_off = std_off + 3600
                if i < len(s) and s[i] != ",":
                    sign, secs, i = _hms(s, i, 24, True)
                    dst_off = -sign * secs
                if i == len(s):
                    start, end = _DEFAULT_START, _DEFAULT_END
                else:
                    if s[i] != ",":
                        raise ValueError
                    parts = s[i + 1 :].split(",")
                    if len(parts) != 2:
                        raise ValueError
                    start, end = _rule(parts[0]), _rule(parts[1])
            elif i != len(s):
                raise ValueError
        except (ValueError, IndexError):
            raise ValueError(f"unknown string format: {s!r}") from None
        self._std_abbr = std
        self._dst_abbr = dst
        self._std_offset = std_off
        self._dst_offset = dst_off
        self._dst_diff = dst_off - std_off
        self._start = start
        self._end = end
        self.hasdst = start is not None
        self._ycache = None

    def _offsets(self):
        return (self._std_offset, self._dst_offset, 0, self._dst_diff)

    # -- the rules, in seconds counted from January 1st 00:00 of a base year ---------------

    def _transitions(self, year, base):
        """(start, end) of DST in ``year``, as local seconds from the start of ``base``.
        ``start`` is in standard time and ``end`` in DST, as in the TZ string."""
        if year == base:
            c = self._ycache
            if c is not None and c[0] == year:
                return c[1], c[2]
        days = _days_before_year(year) - _days_before_year(base)
        start = (days + _rule_day(self._start, year)) * 86400 + self._start[4]
        end = (days + _rule_day(self._end, year)) * 86400 + self._end[4]
        if year == base:
            self._ycache = (year, start, end)
        return start, end

    @staticmethod
    def _near_new_year(ts, year):
        return ts < _MARGIN or ts >= (366 if _isleap(year) else 365) * 86400 - _MARGIN

    def _isdst_local(self, ts, year, fold):
        """Whether the wall time ``ts`` (seconds into ``year``) is in DST, PEP 495 style."""
        if self._near_new_year(ts, year):
            return self._isdst_local_near_new_year(ts, year, fold)
        start, end = self._transitions(year, year)
        diff = self._dst_diff
        # With fold = 0, the period (in local time) with the smaller offset starts at the
        # end of the gap and ends at the end of the fold; with fold = 1 it runs from the
        # start of the gap to the start of the fold: fold XOR (DST is positive).
        if fold == (diff >= 0):
            end -= diff
        else:
            start += diff
        if start < end:
            return start <= ts < end
        return not end <= ts < start

    def _isdst_local_near_new_year(self, ts, year, fold):
        # A local time is valid for an offset if the rules give that offset at the
        # corresponding UTC time, taking the neighbouring years' transitions into account.
        valid = []
        for isdst, off in ((False, self._std_offset), (True, self._dst_offset)):
            if self._isdst_utc_near_new_year(ts - off, year)[0] == isdst:
                valid.append(isdst)
        if len(valid) == 1:
            return valid[0]
        larger = self._dst_offset >= self._std_offset  # isdst of the larger offset
        if valid:  # ambiguous: fold=0 is the first occurrence, with the larger offset
            return larger if fold == 0 else not larger
        return (not larger) if fold == 0 else larger  # imaginary: fold=0 -> offset before

    def _isdst_utc_near_new_year(self, ts, year):
        std, dst = self._std_offset, self._dst_offset
        transitions = []
        for y in (year - 1, year, year + 1):
            start, end = self._transitions(y, year)
            transitions.append((start - std, True))
            transitions.append((end - dst, False))
        # An end at the same instant as the next start sorts first, so a "DST all year"
        # rule such as "0/0,J365/25" stays in DST.
        transitions.sort()
        isdst = not transitions[0][1]
        last_change = None
        i = 0
        n = len(transitions)
        while i < n and transitions[i][0] <= ts:
            trans_ts = transitions[i][0]
            new_isdst = isdst
            while i < n and transitions[i][0] == trans_ts:
                new_isdst = transitions[i][1]
                i += 1
            if new_isdst != isdst:
                isdst = new_isdst
                last_change = trans_ts
        fold = False
        if last_change is not None:
            # A transition to a smaller offset creates a fold just after it.
            shift = -self._dst_diff if isdst else self._dst_diff
            fold = shift > ts - last_change
        return isdst, fold

    def _isdst_utc(self, ts, year):
        """(isdst, fold) for the UTC time ``ts`` (seconds into ``year``)."""
        if self._near_new_year(ts, year):
            return self._isdst_utc_near_new_year(ts, year)
        start, end = self._transitions(year, year)
        start -= self._std_offset
        end -= self._dst_offset
        if start < end:
            isdst = start <= ts < end
        else:
            isdst = not end <= ts < start
        diff = self._dst_diff
        # The ambiguous hour is one dst_diff after the end of positive DST, or one
        # -dst_diff before the start of negative DST.
        if diff > 0:
            fold = end <= ts < end + diff
        else:
            fold = start <= ts < start - diff
        return isdst, fold

    def _isdst(self, dt, fold=None):
        if not self.hasdst:
            return False
        if fold is None:
            fold = getattr(dt, "fold", 0)
        return self._isdst_local(_year_secs(dt), dt.year, fold)

    # -- tzinfo API ----------------------------------------------------------------------

    def utcoffset(self, dt):
        if dt is None:
            return None if self.hasdst else self._tds(dt)[0]
        return self._tds(dt)[1 if self._isdst(dt) else 0]

    def dst(self, dt):
        if dt is None:
            return None if self.hasdst else self._tds(dt)[2]
        return self._tds(dt)[3 if self._isdst(dt) else 2]

    def tzname(self, dt):
        # As dateutil: without a datetime, the standard-time name (even for zones with DST).
        if dt is not None and self._isdst(dt):
            return self._dst_abbr
        return self._std_abbr

    def fromutc(self, dt):
        """The local time for ``dt``, a datetime in UTC with this zone attached. As in
        dateutil, the second of two equal wall times gets ``fold=1``."""
        _check_fromutc(self, dt)
        if not self.hasdst:
            return _shift(dt, self._std_offset)
        isdst, fold = self._isdst_utc(_year_secs(dt), dt.year)
        return _shift(dt, self._dst_offset if isdst else self._std_offset, int(fold))

    def _ambiguous_or_imaginary(self, dt):
        """1 if the wall time ``dt`` is ambiguous, -1 if it does not exist, else 0."""
        if dt is None or not self.hasdst:
            return 0
        ts, year = _year_secs(dt), dt.year
        o0 = self._dst_offset if self._isdst_local(ts, year, 0) else self._std_offset
        o1 = self._dst_offset if self._isdst_local(ts, year, 1) else self._std_offset
        return (o0 > o1) - (o1 > o0)

    def is_ambiguous(self, dt):
        """
        Whether or not the "wall time" of a given datetime is ambiguous in this
        zone.

        :param dt:
            A :py:class:`datetime.datetime`, naive or time zone aware.


        :return:
            Returns ``True`` if ambiguous, ``False`` otherwise.
        """
        return self._ambiguous_or_imaginary(dt) == 1

    def transitions(self, year):
        """
        For a given year, get the DST on and off transition times, expressed
        always on the standard time side. For zones with no transitions, this
        function returns ``None``.

        :param year:
            The year whose transitions you would like to query.

        :return:
            Returns a :class:`tuple` of naive datetimes, ``(dston, dstoff)`` for zones with
            an annual DST transition, or ``None`` for fixed offset zones.
        """
        if not self.hasdst:
            return None
        datetime = _common._classes()[1]
        jan1 = _days_before_year(year) + 1
        start, end = self._transitions(year, year)
        out = []
        for t in (start, end - self._dst_diff):  # the end, on the standard-time side
            days, secs = divmod(t, 86400)
            d = datetime.fromordinal(jan1 + days)
            out.append(datetime(d.year, d.month, d.day, secs // 3600, secs // 60 % 60, secs % 60))
        return tuple(out)

    def __eq__(self, other):
        if not isinstance(other, tzstr):
            return False
        return (
            self._std_abbr == other._std_abbr
            and self._dst_abbr == other._dst_abbr
            and self._std_offset == other._std_offset
            and self._dst_offset == other._dst_offset
            and self._start == other._start
            and self._end == other._end
        )

    __hash__ = None

    def __repr__(self):
        return f"tzstr({self._s!r})"

    def __reduce__(self):
        # A zone from gettz() comes back as gettz(key): the same (cached) zone, key included.
        if self.key is not None:
            return gettz, (self.key,)
        return type(self), (self._s, self._posix_offset)


# ---- zone lookup -------------------------------------------------------------------------


def _zones_path():
    f = __file__
    i = max(f.rfind("/"), f.rfind("\\"))
    return f[: i + 1] + "zones.txt"


def _zone_rule(name):
    """The TZ string for the IANA zone ``name`` from ``zones.txt``, or ``None``. The file is
    sorted, with one ``name rule`` line per zone, and is read a line at a time."""
    key = name + " "
    with open(_zones_path()) as f:
        for line in f:
            if line.startswith(key):
                return line[len(key) :].strip()
            if line > key:
                break
    return None


def available_iana_timezones():
    """The set of IANA zone names :func:`gettz` knows (about 600 strings, so mind the RAM)."""
    out = set()
    with open(_zones_path()) as f:
        for line in f:
            if line.strip():
                out.add(line.split(" ", 1)[0])
    return out


_gettz_cache = {}


def gettz(name=None):
    """
    Retrieve a time zone object from a string representation.

    :param name:
        An IANA zone name such as ``"America/New_York"`` (spaces may stand for
        underscores), or a ``TZ`` string such as ``"EST5EDT,M3.2.0,M11.1.0"``.
        ``None``, ``""`` or ``":"`` looks up the ``TZ`` setting instead, as :func:`tzlocal`
        does (:data:`UTC` if there is none).

    :return:
        A :class:`tzstr` (with :attr:`tzstr.key` set to the zone name) for a known zone, a
        :class:`tzstr` for a TZ string, :data:`UTC` for ``"UTC"``/``"GMT"``, or ``None`` if
        the name is not recognised. The same name gives the same object each time. As in
        dateutil, it never raises for an unknown name, even one that comes from ``TZ``.
    """
    if name and name[0] == ":":
        name = name[1:]
    if not name:
        name = _tz_setting()
        if not name:
            return UTC
    if "\x00" in name:
        return None
    tz = _gettz_cache.get(name)
    if tz is not None:
        return tz
    rule = _zone_rule(name)
    if rule is None and " " in name:
        rule = _zone_rule(name.replace(" ", "_"))
    if rule is not None:
        tz = tzstr(rule, posix_offset=True)
        tz.key = name
    else:
        tz = _gettz_not_a_zone(name)
    if tz is not None:
        _gettz_cache[name] = tz
    return tz


def _gettz_not_a_zone(name):
    """As dateutil: a name with a digit may be a TZ string; "UTC"/"GMT" are UTC."""
    for c in name:
        if c in "0123456789":
            try:
                return tzstr(name)
            except ValueError:
                return None
    if name in {"GMT", "UTC"}:
        return UTC
    return None


def _tz_setting():
    """The ``TZ`` setting, without POSIX's leading ``:``; ``""`` if there is none."""
    import os  # noqa: PLC0415

    return (os.getenv("TZ") or "").lstrip(":")


def tzlocal():
    """
    The local time zone, from the ``TZ`` setting: an IANA name (``TZ = "Europe/London"``)
    or a TZ string (``TZ = "GMT0BST,M3.5.0/1,M10.5.0"``) in ``settings.toml`` on
    CircuitPython, or the ``TZ`` environment variable on CPython. Without one, :data:`UTC`.

    :raises ValueError: if ``TZ`` is set to something :func:`gettz` does not recognise.
    """
    name = _tz_setting()
    if not name:
        return UTC
    tz = gettz(name)
    if tz is None:
        raise ValueError(f"TZ setting not recognised: {name!r}")
    return tz


# ---- helpers -----------------------------------------------------------------------------


def enfold(dt, fold=1):
    """
    Provides a unified interface for assigning the ``fold`` attribute to
    datetimes both before and after the implementation of PEP-495.

    :param fold:
        The value for the ``fold`` attribute in the returned datetime. This
        should be either 0 or 1.

    :return:
        Returns an object for which ``getattr(dt, 'fold', 0)`` returns
        ``fold``.
    """
    if getattr(dt, "fold", 0) == fold:
        return dt
    return dt.replace(fold=fold)


def convert(dt, tz):
    """
    ``dt.astimezone(tz)`` for both datetime libraries: the same instant as the aware
    datetime ``dt``, as a wall time in ``tz``.

    For example, local time from a board clock that ``adafruit_ntp`` set to UTC::

        now = convert(datetime.now().replace(tzinfo=UTC), gettz("America/Chicago"))

    :raises ValueError: if ``dt`` is naive.
    """
    mytz = dt.tzinfo
    if mytz is None:
        raise ValueError("convert() requires an aware datetime")
    if mytz is tz:
        return dt
    off = dt.utcoffset()
    if off is None:
        raise ValueError("convert() requires an aware datetime")
    return tz.fromutc((dt - off).replace(tzinfo=tz))


def datetime_exists(dt, tz=None):
    """
    Given a datetime and a time zone, determine whether or not a given datetime
    would fall in a gap.

    :param dt:
        A :class:`datetime.datetime` (whose time zone will be ignored if ``tz``
        is provided.)

    :param tz:
        A :class:`datetime.tzinfo` with support for the ``fold`` attribute. If
        ``None`` or not provided, the datetime's own time zone will be used.

    :return:
        Returns a boolean value whether or not the "wall time" exists in
        ``tz``.
    """
    if tz is None:
        if dt.tzinfo is None:
            raise ValueError("Datetime is naive and no time zone provided.")
        tz = dt.tzinfo

    dt = dt.replace(tzinfo=None)

    # This is essentially a test of whether or not the datetime can survive
    # a round trip to UTC.
    dt_rt = convert(convert(dt.replace(tzinfo=tz), UTC), tz)
    dt_rt = dt_rt.replace(tzinfo=None)

    return dt == dt_rt


def datetime_ambiguous(dt, tz=None):
    """
    Given a datetime and a time zone, determine whether or not a given datetime
    is ambiguous (i.e if there are two times differentiated only by their DST
    status).

    :param dt:
        A :class:`datetime.datetime` (whose time zone will be ignored if ``tz``
        is provided.)

    :param tz:
        A :class:`datetime.tzinfo` with support for the ``fold`` attribute. If
        ``None`` or not provided, the datetime's own time zone will be used.

    :return:
        Returns a boolean value whether or not the "wall time" is ambiguous in
        ``tz``.
    """
    if tz is None:
        if dt.tzinfo is None:
            raise ValueError("Datetime is naive and no time zone provided.")
        tz = dt.tzinfo

    # If a time zone defines its own "is_ambiguous" function, we'll use that.
    is_ambiguous_fn = getattr(tz, "is_ambiguous", None)
    if is_ambiguous_fn is not None:
        try:
            return tz.is_ambiguous(dt)
        except Exception:  # noqa: BLE001, S110 - as dateutil: fall back to the fold test
            pass

    # If it doesn't come out and tell us it's ambiguous, we'll just check if
    # the fold attribute has any effect on this particular date and time.
    dt = dt.replace(tzinfo=tz)
    wall_0 = enfold(dt, fold=0)
    wall_1 = enfold(dt, fold=1)

    same_offset = wall_0.utcoffset() == wall_1.utcoffset()
    same_dst = wall_0.dst() == wall_1.dst()

    return not (same_offset and same_dst)


def resolve_imaginary(dt):
    """
    Given a datetime that may be imaginary, return an existing datetime.

    This function assumes that an imaginary datetime represents what the
    wall time would be in a zone had the offset transition not occurred, so
    it will always fall forward by the transition's change in offset.

    .. code-block:: python

        >>> NYC = tz.gettz('America/New_York')
        >>> print(tz.resolve_imaginary(datetime(2017, 3, 12, 2, 30, tzinfo=NYC)))
        2017-03-12 03:30:00-04:00

    :param dt:
        A :class:`datetime.datetime` which may or may not exist.

    :return:
        Returns an existing :class:`datetime.datetime`. If ``dt`` was not
        imaginary, the datetime returned is guaranteed to be the same object
        passed to the function.
    """
    if dt.tzinfo is not None and not datetime_exists(dt):
        day = _common._timedelta_for(dt)(hours=24)
        curr_offset = (dt + day).utcoffset()
        old_offset = (dt - day).utcoffset()

        dt += curr_offset - old_offset

    return dt
