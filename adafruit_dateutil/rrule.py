# SPDX-FileCopyrightText: 2003-2011 Gustavo Niemeyer
# SPDX-FileCopyrightText: 2012-2014 Tomi Pieviläinen
# SPDX-FileCopyrightText: 2014-2016 Yaron de Leeuw
# SPDX-FileCopyrightText: 2015- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""
`adafruit_dateutil.rrule`
================================================================================

Recurrence rules as in the `iCalendar RFC 5545 <https://tools.ietf.org/html/rfc5545>`_:
:class:`rrule` ("every 2nd Tuesday", "the last workday of the month"), :class:`rruleset`
(rules and dates, with exclusions) and :func:`rrulestr` (``RRULE``/``DTSTART``/``RDATE``/
``EXDATE`` text).

Port of ``dateutil/rrule.py`` from python-dateutil 3.0.0: the same algorithm and results,
on ``adafruit_datetime`` and standard ``datetime`` objects alike. The occurrences are
``datetime`` objects of the same library as ``dtstart``.

Differences from dateutil:

* Dates are computed with integer day numbers and the per-year masks are small ``bytes``
  objects built on first use, so that the module needs little RAM; nothing is pickled. The
  :func:`rrulestr` parser lives in ``adafruit_dateutil._rrulestr``, imported on first use.
* ``cache=True`` keeps the occurrences in a list once an iteration has run to the end
  (dateutil also fills its cache while iterating, under a thread lock).
* :func:`rrulestr` reads ``DTSTART``, ``UNTIL``, ``RDATE`` and ``EXDATE`` values with
  :func:`adafruit_dateutil.parser.isoparse` (iCalendar's ``19970902T090000``,
  ``19970902T090000Z`` and ``19970902``, and ISO-8601 forms), not with dateutil's fuzzy
  ``parser.parse``; ``tzinfos`` is accepted but unused. Folded lines are split at
  ``\\r\\n``, ``\\r`` and ``\\n`` only.
* On CircuitPython, the default ``wkst`` is ``adafruit_calendar.firstweekday()`` if
  ``adafruit_calendar`` has been imported, else Monday. On CPython it is
  ``calendar.firstweekday()``, as in dateutil.
* ``count`` together with ``until`` gives a ``DeprecationWarning`` only where the
  ``warnings`` module exists.
* An nth weekday (``FR(+60)``) that cannot fall in the period is ignored; dateutil may raise
  ``IndexError`` for some of them.
"""

import sys

from ._common import _classes, _datetime_for, _days_in_month, _isleap, _ord2ymd, _ymd2ord
from ._common import weekday as _weekday

__all__ = [
    "rrule",
    "rruleset",
    "rrulestr",
    "YEARLY",
    "MONTHLY",
    "WEEKLY",
    "DAILY",
    "HOURLY",
    "MINUTELY",
    "SECONDLY",
    "MO",
    "TU",
    "WE",
    "TH",
    "FR",
    "SA",
    "SU",
]

FREQNAMES = ("YEARLY", "MONTHLY", "WEEKLY", "DAILY", "HOURLY", "MINUTELY", "SECONDLY")
YEARLY, MONTHLY, WEEKLY, DAILY, HOURLY, MINUTELY, SECONDLY = range(7)

_MAXYEAR = 9999
_WEEKDAY_NAMES = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
_M366RANGE = (0, 31, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335, 366)
_M365RANGE = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365)


class weekday(_weekday):
    """A weekday for rules: like :class:`adafruit_dateutil._common.weekday`, but ``n``
    cannot be 0."""

    def __init__(self, wkday, n=None):
        if n == 0:
            raise ValueError("Can't create weekday with n==0")
        super().__init__(wkday, n)


MO, TU, WE, TH, FR, SA, SU = weekdays = tuple(weekday(x) for x in range(7))

# Per-day masks for a year plus 7 days (for weeks that cross into the next year), built on
# first use: month, day of month, and minus the negative day of month (-31 .. -1 stored as
# 31 .. 1), for 365- and 366-day years; then 7 * 55 weekdays.
_MASKS = None


def _masks():
    global _MASKS  # noqa: PLW0603 - built once, on first use
    if _MASKS is None:
        mmask = b""
        mday = b""
        nmday = b""
        for month, n in enumerate((31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31), 1):
            mmask += bytes((month,)) * n
            mday += bytes(range(1, n + 1))
            nmday += bytes(range(n, 0, -1))
        mmask += bytes((1,)) * 7
        mday += bytes(range(1, 8))
        nmday += bytes(range(31, 24, -1))
        _MASKS = (
            mmask[:59] + mmask[60:],
            mday[:59] + mday[60:],
            nmday[:31] + nmday[32:],
            mmask,
            mday,
            nmday,
            bytes(range(7)) * 55,
        )
    return _MASKS


def _gcd(a, b):
    while b:
        a, b = b, a % b
    return a


def _default_wkst():
    """The week start for ``wkst=None``: ``calendar.firstweekday()`` on CPython, as in
    dateutil; on CircuitPython, ``adafruit_calendar``'s if it has been imported, else Monday."""
    if sys.implementation.name != "circuitpython":
        import calendar  # noqa: PLC0415

        return calendar.firstweekday()
    cal = sys.modules.get("adafruit_calendar")
    return cal.firstweekday() if cal is not None else 0


def _is_datetime(d):
    return hasattr(d, "hour")


def _now(tzinfo):
    """The current time, without microseconds, in ``tzinfo`` (naive for ``None``)."""
    datetime = _classes()[1]
    if tzinfo is None:
        dt = datetime.now()
    else:
        try:
            dt = datetime.now(tzinfo)
        except NotImplementedError:
            # adafruit_datetime has no time.gmtime: read the clock as UTC, then convert
            dt = tzinfo.fromutc(datetime.now().replace(tzinfo=tzinfo))
    return dt.replace(microsecond=0)


def _islice(iterable, start, stop, step):
    """``list(itertools.islice(iterable, start, stop, step))``."""
    if start < 0 or (stop is not None and stop < 0):
        raise ValueError("Indices for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
    if step < 1:
        raise ValueError("Step for islice() must be a positive integer or None.")
    out = []
    if stop is not None and start >= stop:
        return out
    nxt = start
    i = 0
    for x in iterable:
        if i == nxt:
            out.append(x)
            nxt += step
            if stop is not None and nxt >= stop:
                break
        i += 1
    return out


class rrulebase:
    """What :class:`rrule` and :class:`rruleset` share: iteration, indexing and queries."""

    def __init__(self, cache=False):
        self._cache = [] if cache else None
        self._cache_complete = False
        self._len = None

    def __iter__(self):
        if self._cache_complete:
            return iter(self._cache)
        if self._cache is None:
            return self._iter()
        return self._iter_cached()

    def _iter_cached(self):
        cache = []
        for x in self._iter():
            cache.append(x)
            yield x
        self._cache = cache
        self._cache_complete = True

    def _invalidate_cache(self):
        if self._cache is not None:
            self._cache = []
            self._cache_complete = False
        self._len = None

    def __getitem__(self, item):
        if self._cache_complete:
            return self._cache[item]
        if isinstance(item, slice):
            if item.step and item.step < 0:
                return list(iter(self))[item]
            # As in dateutil, a stop of 0 means "no stop".
            return _islice(self, item.start or 0, item.stop or None, item.step or 1)
        if item >= 0:
            gen = iter(self)
            try:
                for _ in range(item + 1):
                    res = next(gen)
            except StopIteration:
                raise IndexError from None
            return res
        return list(iter(self))[item]

    def __contains__(self, item):
        if self._cache_complete:
            return item in self._cache
        for i in self:
            if i == item:
                return True
            if i > item:
                return False
        return False

    def count(self):
        """Returns the number of recurrences in this set. It will have to go through the
        whole recurrence, if this hasn't been done before."""
        if self._len is None:
            for _ in self:
                pass
        return self._len

    def before(self, dt, inc=False):
        """Returns the last recurrence before the given datetime instance. The inc keyword
        defines what happens if dt is an occurrence. With inc=True, if dt itself is an
        occurrence, it will be returned."""
        last = None
        if inc:
            for i in self:
                if i > dt:
                    break
                last = i
        else:
            for i in self:
                if i >= dt:
                    break
                last = i
        return last

    def after(self, dt, inc=False):
        """Returns the first recurrence after the given datetime instance. The inc keyword
        defines what happens if dt is an occurrence. With inc=True, if dt itself is an
        occurrence, it will be returned."""
        if inc:
            for i in self:
                if i >= dt:
                    return i
        else:
            for i in self:
                if i > dt:
                    return i
        return None

    def xafter(self, dt, count=None, inc=False):
        """
        Generator which yields up to ``count`` recurrences after the given datetime
        instance, equivalent to :meth:`after`.

        :param dt: The datetime at which to start generating recurrences.
        :param count: The maximum number of recurrences to generate. If ``None`` (default),
            dates are generated until the recurrence rule is exhausted.
        :param inc: If ``dt`` is an instance of the rule and ``inc`` is ``True``, it is included
            in the output.

        :yields: Yields a sequence of ``datetime`` objects.
        """
        n = 0
        for d in self:
            if d >= dt if inc else d > dt:
                if count is not None:
                    n += 1
                    if n > count:
                        break
                yield d

    def between(self, after, before, inc=False, count=1):
        """Returns all the occurrences of the rrule between after and before. The inc
        keyword defines what happens if after and/or before are themselves occurrences.
        With inc=True, they will be included in the list, if they are found in the
        recurrence set."""
        started = False
        result = []
        if inc:
            for i in self:
                if i > before:
                    break
                if not started:
                    if i >= after:
                        started = True
                        result.append(i)
                else:
                    result.append(i)
        else:
            for i in self:
                if i >= before:
                    break
                if not started:
                    if i > after:
                        started = True
                        result.append(i)
                else:
                    result.append(i)
        return result


def _as_tuple(value):
    return (value,) if isinstance(value, int) else value


class rrule(rrulebase):
    """
    A recurrence rule. It accepts all the keywords defined in the RFC as its constructor
    parameters (except byday, which was renamed to byweekday) and more::

        rrule(freq, dtstart=None, interval=1, wkst=None, count=None, until=None,
              bysetpos=None, bymonth=None, bymonthday=None, byyearday=None,
              byeaster=None, byweekno=None, byweekday=None, byhour=None,
              byminute=None, bysecond=None, cache=False)

    ``freq`` must be one of ``YEARLY``, ``MONTHLY``, ``WEEKLY``, ``DAILY``, ``HOURLY``,
    ``MINUTELY`` or ``SECONDLY``.

    Per RFC section 3.3.10, recurrence instances falling on invalid dates and times are
    ignored rather than coerced: ``rrule(MONTHLY, count=4, dtstart=datetime(2014, 12,
    31))`` gives Dec 31, Jan 31, Mar 31 and May 31.

    :param dtstart: The recurrence start (a ``date`` or ``datetime``). Besides being the
        base for the recurrence, missing parameters in the final recurrence instances will
        also be extracted from this date. If not given, ``datetime.now()`` will be used
        instead.
    :param interval: The interval between each freq iteration: with ``YEARLY``, 2 means
        every two years; with ``HOURLY``, every two hours. The default is 1.
    :param wkst: The week start day: one of the MO, TU, WE constants, or an integer
        (0 = Monday). It affects recurrences based on weekly periods.
    :param count: How many occurrences will be generated. Must not be used together with
        ``until`` (RFC 5545).
    :param until: The upper-bound limit (a ``date`` or ``datetime``, inclusive) of the
        recurrence. If ``dtstart`` is timezone-aware, ``until`` must be too (in UTC per
        the RFC).
    :param bysetpos: An integer, or a sequence of integers, positive or negative: the nth
        occurrence(s) of the rule inside the frequency period. For example, ``bysetpos=-1``
        with ``MONTHLY`` and ``byweekday=(MO, TU, WE, TH, FR)`` is the last workday of every
        month.
    :param bymonth: The month(s) to apply the recurrence to.
    :param bymonthday: The day(s) of the month to apply the recurrence to (negative counts
        from the end of the month).
    :param byyearday: The day(s) of the year to apply the recurrence to.
    :param byeaster: Offset(s) from Easter Sunday (0 is Easter Sunday itself). An
        extension to the RFC.
    :param byweekno: ISO-8601 week number(s): the first week of the year is the one with at
        least four days of the new year.
    :param byweekday: A weekday as an integer (0 = MO) or one of the constants MO, TU..., or
        a sequence of them. With ``n`` (``FR(+1)``, ``SU(-1)``) it is the nth such weekday
        of the period (``MONTHLY``, or ``YEARLY`` with or without ``bymonth``).
    :param byhour: The hour(s) to apply the recurrence to.
    :param byminute: The minute(s) to apply the recurrence to.
    :param bysecond: The second(s) to apply the recurrence to.
    :param cache: Keep the occurrences in a list once they have all been computed, which
        makes repeated queries on a finite rule faster.
    """

    def __init__(
        self,
        freq,
        dtstart=None,
        interval=1,
        wkst=None,
        count=None,
        until=None,
        bysetpos=None,
        bymonth=None,
        bymonthday=None,
        byyearday=None,
        byeaster=None,
        byweekno=None,
        byweekday=None,
        byhour=None,
        byminute=None,
        bysecond=None,
        cache=False,
    ):
        super().__init__(cache)
        if not dtstart:
            dtstart = _now(until.tzinfo if until and getattr(until, "tzinfo", None) else None)
        elif not _is_datetime(dtstart):
            dtstart = _datetime_for(dtstart)(dtstart.year, dtstart.month, dtstart.day)
        else:
            dtstart = dtstart.replace(microsecond=0)
        self._dtstart = dtstart
        self._tzinfo = dtstart.tzinfo
        self._freq = freq
        self._interval = interval
        self._count = count

        # The original byxxx rules, if they are provided, as the _byxxx attributes do not
        # necessarily map to the inputs; used by __str__ and replace().
        self._original_rule = {}

        if until and not _is_datetime(until):
            until = _datetime_for(until)(until.year, until.month, until.day)
        self._until = until

        if self._dtstart and self._until:
            if (self._dtstart.tzinfo is not None) != (self._until.tzinfo is not None):
                # RFC 5545 section 3.3.10: with a DTSTART in UTC or local time with a time
                # zone, UNTIL MUST be specified as a date with UTC time.
                raise ValueError(
                    "RRULE UNTIL values must be specified in UTC when DTSTART is timezone-aware"
                )

        if count is not None and until:
            try:
                from warnings import warn  # noqa: PLC0415 - only when needed

                warn(
                    "Using both 'count' and 'until' is inconsistent with RFC 5545"
                    " and has been deprecated in dateutil. Future versions will "
                    "raise an error.",
                    DeprecationWarning,
                )
            except (ImportError, NameError):
                pass

        if wkst is None:
            self._wkst = _default_wkst()
        elif isinstance(wkst, int):
            self._wkst = wkst
        else:
            self._wkst = wkst.weekday

        if bysetpos is None:
            self._bysetpos = None
        else:
            self._bysetpos = tuple(_as_tuple(bysetpos))
            for pos in self._bysetpos:
                if pos == 0 or not -366 <= pos <= 366:
                    raise ValueError("bysetpos must be between 1 and 366, or between -366 and -1")

        if self._bysetpos:
            self._original_rule["bysetpos"] = self._bysetpos

        if (
            byweekno is None
            and byyearday is None
            and bymonthday is None
            and byweekday is None
            and byeaster is None
        ):
            if freq == YEARLY:
                if bymonth is None:
                    bymonth = dtstart.month
                    self._original_rule["bymonth"] = None
                bymonthday = dtstart.day
                self._original_rule["bymonthday"] = None
            elif freq == MONTHLY:
                bymonthday = dtstart.day
                self._original_rule["bymonthday"] = None
            elif freq == WEEKLY:
                byweekday = dtstart.weekday()
                self._original_rule["byweekday"] = None

        # bymonth
        if bymonth is None:
            self._bymonth = None
        else:
            self._bymonth = tuple(sorted(set(_as_tuple(bymonth))))
            if "bymonth" not in self._original_rule:
                self._original_rule["bymonth"] = self._bymonth

        # byyearday
        if byyearday is None:
            self._byyearday = None
        else:
            self._byyearday = tuple(sorted(set(_as_tuple(byyearday))))
            self._original_rule["byyearday"] = self._byyearday

        # byeaster
        if byeaster is not None:
            if isinstance(byeaster, int):
                self._byeaster = (byeaster,)
            else:
                self._byeaster = tuple(sorted(byeaster))
            self._original_rule["byeaster"] = self._byeaster
        else:
            self._byeaster = None

        # bymonthday
        if bymonthday is None:
            self._bymonthday = ()
            self._bynmonthday = ()
        else:
            bymonthday = set(_as_tuple(bymonthday))  # Ensure it's unique
            self._bymonthday = tuple(sorted(x for x in bymonthday if x > 0))
            self._bynmonthday = tuple(sorted(x for x in bymonthday if x < 0))
            # Storing positive numbers first, then negative numbers
            if "bymonthday" not in self._original_rule:
                self._original_rule["bymonthday"] = self._bymonthday + self._bynmonthday

        # byweekno
        if byweekno is None:
            self._byweekno = None
        else:
            self._byweekno = tuple(sorted(set(_as_tuple(byweekno))))
            self._original_rule["byweekno"] = self._byweekno

        # byweekday / bynweekday
        if byweekday is None:
            self._byweekday = None
            self._bynweekday = None
        else:
            if isinstance(byweekday, int) or hasattr(byweekday, "n"):
                byweekday = (byweekday,)
            self._byweekday = set()
            self._bynweekday = set()
            for wday in byweekday:
                if isinstance(wday, int):
                    self._byweekday.add(wday)
                elif not wday.n or freq > MONTHLY:
                    self._byweekday.add(wday.weekday)
                else:
                    self._bynweekday.add((wday.weekday, wday.n))

            if not self._byweekday:
                self._byweekday = None
            elif not self._bynweekday:
                self._bynweekday = None

            orig = []
            if self._byweekday is not None:
                self._byweekday = tuple(sorted(self._byweekday))
                orig.extend(weekday(x) for x in self._byweekday)
            if self._bynweekday is not None:
                self._bynweekday = tuple(sorted(self._bynweekday))
                orig.extend(weekday(*x) for x in self._bynweekday)
            if "byweekday" not in self._original_rule:
                self._original_rule["byweekday"] = tuple(orig)

        # byhour
        if byhour is None:
            self._byhour = (dtstart.hour,) if freq < HOURLY else None
        else:
            byhour = _as_tuple(byhour)
            if freq == HOURLY:
                byhour = self._construct_byset(dtstart.hour, byhour, 24)
            self._byhour = tuple(sorted(set(byhour)))
            self._original_rule["byhour"] = self._byhour

        # byminute
        if byminute is None:
            self._byminute = (dtstart.minute,) if freq < MINUTELY else None
        else:
            byminute = _as_tuple(byminute)
            if freq == MINUTELY:
                byminute = self._construct_byset(dtstart.minute, byminute, 60)
            self._byminute = tuple(sorted(set(byminute)))
            self._original_rule["byminute"] = self._byminute

        # bysecond
        if bysecond is None:
            self._bysecond = (dtstart.second,) if freq < SECONDLY else None
        else:
            bysecond = _as_tuple(bysecond)
            if freq == SECONDLY:
                bysecond = self._construct_byset(dtstart.second, bysecond, 60)
            self._bysecond = tuple(sorted(set(bysecond)))
            self._original_rule["bysecond"] = self._bysecond

        # Times of day as (hour, minute, second) tuples, in order.
        if self._freq >= HOURLY:
            self._timeset = None
        else:
            self._timeset = tuple(
                sorted(
                    (hour, minute, second)
                    for hour in self._byhour
                    for minute in self._byminute
                    for second in self._bysecond
                )
            )

    def __str__(self):
        """
        Output a string that would generate this RRULE if passed to rrulestr. This is mostly
        compatible with RFC5545, except for the dateutil-specific extension BYEASTER.
        """
        output = []
        if self._dtstart:
            output.append("DTSTART:" + _ical(self._dtstart))

        parts = ["FREQ=" + FREQNAMES[self._freq]]
        if self._interval != 1:
            parts.append("INTERVAL=" + str(self._interval))
        if self._wkst:
            parts.append("WKST=" + _WEEKDAY_NAMES[self._wkst])
        if self._count is not None:
            parts.append("COUNT=" + str(self._count))
        if self._until:
            parts.append("UNTIL=" + _ical(self._until))

        rule = self._original_rule
        for name, key in (
            ("BYSETPOS", "bysetpos"),
            ("BYMONTH", "bymonth"),
            ("BYMONTHDAY", "bymonthday"),
            ("BYYEARDAY", "byyearday"),
            ("BYWEEKNO", "byweekno"),
            ("BYDAY", "byweekday"),
            ("BYHOUR", "byhour"),
            ("BYMINUTE", "byminute"),
            ("BYSECOND", "bysecond"),
            ("BYEASTER", "byeaster"),
        ):
            value = rule.get(key)
            if value:
                if key == "byweekday":
                    # The str() of weekday objects is not RFC 5545 syntax.
                    vals = (
                        f"{w.n:+d}{_WEEKDAY_NAMES[w.weekday]}" if w.n else repr(w) for w in value
                    )
                else:
                    vals = (str(v) for v in value)
                parts.append(name + "=" + ",".join(vals))

        output.append("RRULE:" + ";".join(parts))
        return "\n".join(output)

    def replace(self, **kwargs):
        """Return new rrule with same attributes except for those attributes given new
        values by whichever keyword arguments are specified."""
        new_kwargs = {
            "interval": self._interval,
            "count": self._count,
            "dtstart": self._dtstart,
            "freq": self._freq,
            "until": self._until,
            "wkst": self._wkst,
            "cache": self._cache is not None,
        }
        new_kwargs.update(self._original_rule)
        new_kwargs.update(kwargs)
        return rrule(**new_kwargs)

    def _gettimeset(self, freq, hour, minute, second):
        if freq == HOURLY:
            return [(hour, m, s) for m in self._byminute for s in self._bysecond]
        if freq == MINUTELY:
            return [(hour, minute, s) for s in self._bysecond]
        return ((hour, minute, second),)

    def _iter(self):
        dts = self._dtstart
        year, month, day = dts.year, dts.month, dts.day
        hour, minute, second = dts.hour, dts.minute, dts.second
        weekday = dts.weekday()

        # Some local variables to speed things up a bit
        freq = self._freq
        interval = self._interval
        wkst = self._wkst
        until = self._until
        bymonth = self._bymonth
        byweekno = self._byweekno
        byyearday = self._byyearday
        byweekday = self._byweekday
        byeaster = self._byeaster
        bymonthday = self._bymonthday
        # The masks store -day as a positive number: compare with -bynmonthday.
        bynmonthday = tuple(-x for x in self._bynmonthday)
        bysetpos = self._bysetpos
        byhour = self._byhour
        byminute = self._byminute
        bysecond = self._bysecond

        # Occurrences have dtstart's time zone object, so comparisons with dtstart (and with
        # an until in the same zone) are plain field comparisons.
        cls = _datetime_for(dts)
        tzinfo = self._tzinfo
        start_key = (dts.toordinal(), hour, minute, second)
        until_key = None
        if until is not None and until.tzinfo is tzinfo:
            until_key = (
                until.toordinal(),
                until.hour,
                until.minute,
                until.second,
                until.microsecond,
            )

        ii = _iterinfo(self)
        ii.rebuild(year, month)

        if freq < HOURLY:
            timeset = self._timeset
        elif (
            (byhour and hour not in byhour)
            or (freq >= MINUTELY and byminute and minute not in byminute)
            or (freq >= SECONDLY and bysecond and second not in bysecond)
        ):
            timeset = ()
        else:
            timeset = self._gettimeset(freq, hour, minute, second)

        total = 0
        count = self._count
        while True:
            # The day numbers (from Jan 1 of `year`) of this period
            yearlen = ii.yearlen
            if freq == YEARLY:
                start, end = 0, yearlen
            elif freq == MONTHLY:
                start, end = ii.mrange[month - 1], ii.mrange[month]
            else:
                start = _ymd2ord(year, month, day) - ii.yearordinal
                end = start + 1
                if freq == WEEKLY:
                    # This will cross the year boundary, if necessary.
                    wdaymask = ii.wdaymask
                    for _ in range(6):
                        if wdaymask[end] == wkst:
                            break
                        end += 1

            # Do the "hard" work ;-)
            mmask = ii.mmask
            wdaymask = ii.wdaymask
            wnomask = ii.wnomask
            nwdaymask = ii.nwdaymask
            eastermask = ii.eastermask
            mdaymask = ii.mdaymask
            nmdaymask = ii.nmdaymask
            nextyearlen = ii.nextyearlen
            days = []
            filtered = False
            for i in range(start, end):
                if (
                    (bymonth and mmask[i] not in bymonth)
                    or (byweekno and not wnomask[i])
                    or (byweekday and wdaymask[i] not in byweekday)
                    or (nwdaymask and not nwdaymask[i])
                    or (byeaster and not eastermask[i])
                    or (
                        (bymonthday or bynmonthday)
                        and mdaymask[i] not in bymonthday
                        and nmdaymask[i] not in bynmonthday
                    )
                    or (
                        byyearday
                        and (
                            (
                                i < yearlen
                                and i + 1 not in byyearday
                                and -yearlen + i not in byyearday
                            )
                            or (
                                i >= yearlen
                                and i + 1 - yearlen not in byyearday
                                and -nextyearlen + i - yearlen not in byyearday
                            )
                        )
                    )
                ):
                    filtered = True
                else:
                    days.append(i)

            # Output results: (day number, (hour, minute, second)) pairs, in order
            if bysetpos and timeset:
                ntimes = len(timeset)
                pairs = []
                for pos in bysetpos:
                    if pos < 0:
                        daypos, timepos = divmod(pos, ntimes)
                    else:
                        daypos, timepos = divmod(pos - 1, ntimes)
                    try:
                        pair = (days[daypos], timeset[timepos])
                    except IndexError:
                        continue
                    if pair not in pairs:
                        pairs.append(pair)
                pairs.sort()
            else:
                pairs = ((i, t) for i in days for t in timeset)

            yearordinal = ii.yearordinal
            for i, t in pairs:
                ordinal = yearordinal + i
                h, m, s = t
                res = None
                if until is not None:
                    if until_key is not None:
                        past = (ordinal, h, m, s, 0) > until_key
                    else:
                        y, mo, d = _ord2ymd(ordinal)
                        res = cls(y, mo, d, h, m, s, 0, tzinfo)
                        past = res > until
                    if past:
                        self._len = total
                        return
                if (ordinal, h, m, s) >= start_key:
                    if count is not None:
                        count -= 1
                        if count < 0:
                            self._len = total
                            return
                    total += 1
                    if res is None:
                        y, mo, d = _ord2ymd(ordinal)
                        res = cls(y, mo, d, h, m, s, 0, tzinfo)
                    yield res

            # Handle frequency and interval
            fixday = False
            if freq == YEARLY:
                year += interval
                if year > _MAXYEAR:
                    self._len = total
                    return
                ii.rebuild(year, month)
            elif freq == MONTHLY:
                month += interval
                if month > 12:
                    div, mod = divmod(month, 12)
                    month = mod
                    year += div
                    if month == 0:
                        month = 12
                        year -= 1
                    if year > _MAXYEAR:
                        self._len = total
                        return
                ii.rebuild(year, month)
            elif freq == WEEKLY:
                if wkst > weekday:
                    day += -(weekday + 1 + (6 - wkst)) + interval * 7
                else:
                    day += -(weekday - wkst) + interval * 7
                weekday = wkst
                fixday = True
            elif freq == DAILY:
                day += interval
                fixday = True
            elif freq == HOURLY:
                if filtered:
                    # Jump to one iteration before next day
                    hour += ((23 - hour) // interval) * interval

                if byhour:
                    ndays, hour = self._mod_distance(hour, byhour, 24)
                else:
                    ndays, hour = divmod(hour + interval, 24)

                if ndays:
                    day += ndays
                    fixday = True

                timeset = self._gettimeset(freq, hour, minute, second)
            elif freq == MINUTELY:
                if filtered:
                    # Jump to one iteration before next day
                    minute += ((1439 - (hour * 60 + minute)) // interval) * interval

                valid = False
                rep_rate = 24 * 60
                for _ in range(rep_rate // _gcd(interval, rep_rate)):
                    if byminute:
                        nhours, minute = self._mod_distance(minute, byminute, 60)
                    else:
                        nhours, minute = divmod(minute + interval, 60)

                    div, hour = divmod(hour + nhours, 24)
                    if div:
                        day += div
                        fixday = True
                        filtered = False

                    if not byhour or hour in byhour:
                        valid = True
                        break

                if not valid:
                    raise ValueError(
                        "Invalid combination of interval and byhour resulting in empty rule."
                    )

                timeset = self._gettimeset(freq, hour, minute, second)
            elif freq == SECONDLY:
                if filtered:
                    # Jump to one iteration before next day
                    second += (
                        (86399 - (hour * 3600 + minute * 60 + second)) // interval
                    ) * interval

                rep_rate = 24 * 3600
                valid = False
                for _ in range(rep_rate // _gcd(interval, rep_rate)):
                    if bysecond:
                        nminutes, second = self._mod_distance(second, bysecond, 60)
                    else:
                        nminutes, second = divmod(second + interval, 60)

                    div, minute = divmod(minute + nminutes, 60)
                    if div:
                        hour += div
                        div, hour = divmod(hour, 24)
                        if div:
                            day += div
                            fixday = True

                    if (
                        (not byhour or hour in byhour)
                        and (not byminute or minute in byminute)
                        and (not bysecond or second in bysecond)
                    ):
                        valid = True
                        break

                if not valid:
                    raise ValueError(
                        "Invalid combination of interval, byhour and byminute resulting in empty"
                        " rule."
                    )

                timeset = self._gettimeset(freq, hour, minute, second)

            if fixday and day > 28:
                daysinmonth = _days_in_month(year, month)
                if day > daysinmonth:
                    while day > daysinmonth:
                        day -= daysinmonth
                        month += 1
                        if month == 13:
                            month = 1
                            year += 1
                            if year > _MAXYEAR:
                                self._len = total
                                return
                        daysinmonth = _days_in_month(year, month)
                    ii.rebuild(year, month)

    def _construct_byset(self, start, byxxx, base):
        """
        If a `BYXXX` sequence is passed to the constructor at the same level as `FREQ` (e.g.
        `FREQ=HOURLY,BYHOUR={2,4,7},INTERVAL=3`), there are some specifications which cannot
        be reached given some starting conditions: whenever the interval is not coprime with
        the base of a given unit and the difference between the starting position and the
        ending position is not coprime with the greatest common denominator between the
        interval and the base. For example, with a FREQ of hourly starting at 17:00 and an
        interval of 4, the only valid values for BYHOUR would be {21, 1, 5, 9, 13, 17},
        because 4 and 24 are not coprime.

        Returns the reachable values as a set; raises ValueError if there are none, as this
        results in an empty rrule.
        """
        cset = set()
        i_gcd = _gcd(self._interval, base)
        for num in byxxx:
            # Use divmod rather than % because we need to wrap negative nums.
            if i_gcd == 1 or divmod(num - start, i_gcd)[1] == 0:
                cset.add(num)
        if not cset:
            raise ValueError("Invalid rrule byxxx generates an empty set.")
        return cset

    def _mod_distance(self, value, byxxx, base):
        """
        The next value in a sequence where the `FREQ` parameter is specified along with a
        `BYXXX` parameter at the same "level" (e.g. `HOURLY` specified with `BYHOUR`):
        ``divmod(n * interval, base)`` added to ``value``, where `n` is the smallest number
        of `interval` repetitions until the next value in `byxxx` is found. Returns None if
        none is found within `base` iterations.
        """
        accumulator = 0
        for _ in range(base):
            # Using divmod() over % to account for negative intervals
            div, value = divmod(value + self._interval, base)
            accumulator += div
            if value in byxxx:
                return (accumulator, value)
        return None


def _ical(dt):
    """``dt`` as iCalendar text, ``YYYYMMDDTHHMMSS`` (the time zone is not shown, as in
    dateutil)."""
    return f"{dt.year:04d}{dt.month:02d}{dt.day:02d}T{dt.hour:02d}{dt.minute:02d}{dt.second:02d}"


class _iterinfo:
    """The per-year (and per-month) masks of one iteration of an :class:`rrule`."""

    def __init__(self, rr):
        self.rrule = rr
        self.lastyear = None
        self.lastmonth = None
        self.yearlen = self.nextyearlen = self.yearordinal = self.yearweekday = None
        self.mmask = self.mrange = self.mdaymask = self.nmdaymask = None
        self.wdaymask = self.wnomask = self.nwdaymask = self.eastermask = None

    def rebuild(self, year, month):
        # Every mask is 7 days longer to handle cross-year weekly periods.
        rr = self.rrule
        if year != self.lastyear:
            self.yearlen = 365 + _isleap(year)
            self.nextyearlen = 365 + _isleap(year + 1)
            self.yearordinal = _ymd2ord(year, 1, 1)
            self.yearweekday = wday = (self.yearordinal + 6) % 7

            masks = _masks()
            k = 0 if self.yearlen == 365 else 3
            self.mmask, self.mdaymask, self.nmdaymask = masks[k : k + 3]
            self.wdaymask = masks[6][wday:]
            self.mrange = _M365RANGE if self.yearlen == 365 else _M366RANGE

            if not rr._byweekno:
                self.wnomask = None
            else:
                self.wnomask = bytearray(self.yearlen + 7)
                no1wkst = firstwkst = (7 - self.yearweekday + rr._wkst) % 7
                if no1wkst >= 4:
                    no1wkst = 0
                    # Number of days in the year, plus the days we got from last year.
                    wyearlen = self.yearlen + (self.yearweekday - rr._wkst) % 7
                else:
                    # Number of days in the year, minus the days we left in last year.
                    wyearlen = self.yearlen - no1wkst
                div, mod = divmod(wyearlen, 7)
                numweeks = div + mod // 4
                for n in rr._byweekno:
                    if n < 0:
                        n += numweeks + 1  # noqa: PLW2901 - as in dateutil
                    if not 0 < n <= numweeks:
                        continue
                    if n > 1:
                        i = no1wkst + (n - 1) * 7
                        if no1wkst != firstwkst:
                            i -= 7 - firstwkst
                    else:
                        i = no1wkst
                    for _ in range(7):
                        self.wnomask[i] = 1
                        i += 1
                        if self.wdaymask[i] == rr._wkst:
                            break
                if 1 in rr._byweekno:
                    # Check week number 1 of next year as well
                    i = no1wkst + numweeks * 7
                    if no1wkst != firstwkst:
                        i -= 7 - firstwkst
                    if i < self.yearlen:
                        # If week starts in next year, we don't care about it.
                        for _ in range(7):
                            self.wnomask[i] = 1
                            i += 1
                            if self.wdaymask[i] == rr._wkst:
                                break
                if no1wkst:
                    # Check last week number of last year as well. If no1wkst is 0, either
                    # the year started on week start, or week number 1 got days from last
                    # year, so there are no days from last year's last week number in this
                    # year.
                    if -1 not in rr._byweekno:
                        lyearweekday = (_ymd2ord(year - 1, 1, 1) + 6) % 7
                        lno1wkst = (7 - lyearweekday + rr._wkst) % 7
                        lyearlen = 365 + _isleap(year - 1)
                        if lno1wkst >= 4:
                            lno1wkst = 0
                            lnumweeks = 52 + (lyearlen + (lyearweekday - rr._wkst) % 7) % 7 // 4
                        else:
                            lnumweeks = 52 + (self.yearlen - no1wkst) % 7 // 4
                    else:
                        lnumweeks = -1
                    if lnumweeks in rr._byweekno:
                        for i in range(no1wkst):
                            self.wnomask[i] = 1

        if rr._bynweekday and (month != self.lastmonth or year != self.lastyear):
            ranges = []
            if rr._freq == YEARLY:
                if rr._bymonth:
                    for m in rr._bymonth:
                        ranges.append(self.mrange[m - 1 : m + 1])
                else:
                    ranges = [(0, self.yearlen)]
            elif rr._freq == MONTHLY:
                ranges = [self.mrange[month - 1 : month + 1]]
            if ranges:
                # Weekly frequency won't get here, so we may not care about cross-year
                # weekly periods.
                self.nwdaymask = bytearray(self.yearlen)
                wdaymask = self.wdaymask
                for first, last in ranges:
                    last -= 1  # noqa: PLW2901 - as in dateutil
                    for wday, n in rr._bynweekday:
                        if n < 0:
                            i = last + (n + 1) * 7
                            if i < first:
                                continue
                            i -= (wdaymask[i] - wday) % 7
                        else:
                            i = first + (n - 1) * 7
                            if i > last:
                                continue
                            i += (7 - wdaymask[i] + wday) % 7
                        if first <= i <= last:
                            self.nwdaymask[i] = 1

        if rr._byeaster:
            from .easter import easter  # noqa: PLC0415 - only for byeaster rules

            self.eastermask = bytearray(self.yearlen + 7)
            eyday = easter(year).toordinal() - self.yearordinal
            for offset in rr._byeaster:
                self.eastermask[eyday + offset] = 1

        self.lastyear = year
        self.lastmonth = month


class rruleset(rrulebase):
    """The rruleset type allows more complex recurrence setups, mixing multiple rules,
    dates, exclusion rules, and exclusion dates.

    :param cache: Keep the occurrences in a list once they have all been computed.
    """

    def __init__(self, cache=False):
        super().__init__(cache)
        self._rrule = []
        self._rdate = []
        self._exrule = []
        self._exdate = []

    def rrule(self, rrule):
        """Include the given :class:`rrule` instance in the recurrence set generation."""
        self._rrule.append(rrule)
        self._invalidate_cache()

    def rdate(self, rdate):
        """Include the given ``datetime`` instance in the recurrence set generation."""
        self._rdate.append(rdate)
        self._invalidate_cache()

    def exrule(self, exrule):
        """Include the given rrule instance in the recurrence set exclusion list. Dates which
        are part of the given recurrence rules will not be generated, even if some inclusive
        rrule or rdate matches them."""
        self._exrule.append(exrule)
        self._invalidate_cache()

    def exdate(self, exdate):
        """Include the given datetime instance in the recurrence set exclusion list. Dates
        included that way will not be generated, even if some inclusive rrule or rdate
        matches them."""
        self._exdate.append(exdate)
        self._invalidate_cache()

    def _iter(self):
        # A k-way merge of [next value, iterator] items (dateutil uses heapq; the number of
        # sources is small, so a linear scan for the smallest is enough).
        rlist = []
        self._rdate.sort()
        _additem(rlist, iter(self._rdate))
        for x in self._rrule:
            _additem(rlist, iter(x))
        exlist = []
        self._exdate.sort()
        _additem(exlist, iter(self._exdate))
        for x in self._exrule:
            _additem(exlist, iter(x))
        lastdt = None
        total = 0
        while rlist:
            ritem = _smallest(rlist)
            if not lastdt or lastdt != ritem[0]:
                while exlist:
                    exitem = _smallest(exlist)
                    if not exitem[0] < ritem[0]:
                        break
                    _advance(exlist, exitem)
                if not exlist or ritem[0] != _smallest(exlist)[0]:
                    total += 1
                    yield ritem[0]
                lastdt = ritem[0]
            _advance(rlist, ritem)
        self._len = total


def _additem(items, gen):
    try:
        items.append([next(gen), gen])
    except StopIteration:
        pass


def _smallest(items):
    best = items[0]
    for item in items:
        if item[0] < best[0]:
            best = item
    return best


def _advance(items, item):
    try:
        item[0] = next(item[1])
    except StopIteration:
        for k, x in enumerate(items):
            if x is item:
                del items[k]
                break


def rrulestr(
    s,
    dtstart=None,
    cache=False,
    unfold=False,
    forceset=False,
    compatible=False,
    ignoretz=False,
    tzids=None,
    tzinfos=None,  # accepted for compatibility; only ISO dates are parsed
):
    """Parses a string representation of a recurrence rule or set of recurrence rules.

    :param s: Required, a string defining one or more recurrence rules.
    :param dtstart: If given, used as the default recurrence start if not specified in the
        rule string.
    :param cache: If set ``True`` caching of results will be enabled.
    :param unfold: If set ``True`` indicates that a rule string is split over more than one
        line and should be joined before processing.
    :param forceset: If set ``True`` forces a :class:`rruleset` to be returned.
    :param compatible: If set ``True`` forces ``unfold`` and ``forceset`` to be ``True``.
    :param ignoretz: If set ``True``, time zones in parsed strings are ignored and a naive
        ``datetime`` object is returned.
    :param tzids: If given, a callable or mapping used to retrieve a ``tzinfo`` from a
        ``TZID`` name. Defaults to :func:`adafruit_dateutil.tz.gettz`.
    :param tzinfos: Accepted for compatibility with dateutil and unused: dates are read with
        :func:`adafruit_dateutil.parser.isoparse`, which takes no time zone names.

    :return: Returns a :class:`rruleset` or :class:`rrule`
    """
    from ._rrulestr import parse  # noqa: PLC0415 - the parser is imported on first use

    return parse(s, dtstart, cache, unfold, forceset, compatible, ignoretz, tzids)
