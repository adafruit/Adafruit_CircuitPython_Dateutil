# SPDX-FileCopyrightText: 2003-2011 Gustavo Niemeyer
# SPDX-FileCopyrightText: 2012-2014 Tomi Pieviläinen
# SPDX-FileCopyrightText: 2014-2016 Yaron de Leeuw
# SPDX-FileCopyrightText: 2015- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""
`adafruit_dateutil.relativedelta`
================================================================================

:class:`relativedelta`: calendar arithmetic ("one month later", "the last Friday of the
month") on ``date`` and ``datetime`` objects, plus the weekday objects ``MO`` .. ``SU``.

Port of ``dateutil/relativedelta.py`` from python-dateutil 3.0.0. It works on
``adafruit_datetime`` and standard ``datetime`` objects alike, and returns the type it was
given (a ``date`` becomes a ``datetime`` only when the delta has a time part, as in
dateutil).

Differences from dateutil:

* Put the delta first, ``relativedelta(...) + d``, for code that must run on every build:
  ``d + relativedelta(...)`` and ``d - relativedelta(...)`` need reflected operators
  (``__radd__``/``__rsub__``), which CircuitPython has on full builds only.
* Dates are computed with integer day numbers, not ``date.replace`` and ``timedelta``
  (``adafruit_datetime`` lacks ``date.replace`` and ``date + timedelta``). Results are the
  same; fractional days, hours etc. are rounded to the microsecond as ``timedelta`` does, but
  with the board's float precision.
* A bad month gives ``ValueError`` (dateutil gives ``calendar.IllegalMonthError``, also a
  ``ValueError``); a non-integer absolute field (``day=1.5``) is not warned about.
"""

from ._common import (
    _DAYS_BEFORE_MONTH,
    _DAYS_IN_MONTH,
    _MAXORDINAL,
    _datetime_for,
    _days_in_month,
    _isleap,
    _ord2ymd,
    _ymd2ord,
)
from ._common import weekday as _weekday

MO, TU, WE, TH, FR, SA, SU = weekdays = tuple(_weekday(x) for x in range(7))

__all__ = ["relativedelta", "MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def _split(days, hours, minutes, seconds, microseconds):
    """Normalize a duration to ``(days, seconds 0..86399, microseconds 0..999999)``,
    rounding to the microsecond like ``timedelta``. Integers stay small (no long ints)."""
    for x in (days, hours, minutes, seconds, microseconds):
        if not isinstance(x, int):
            break
    else:
        carry, microseconds = divmod(microseconds, 1000000)
        carry, seconds = divmod((hours * 60 + minutes) * 60 + seconds + carry, 86400)
        return days + carry, seconds, microseconds
    # Whole units are summed as ints and only the fractions as floats, so that values such as
    # 1.5 days or 5.25 hours stay exact with the boards' single-precision floats.
    whole = 0
    frac = 0.0
    for value, unit in ((hours, 3600), (minutes, 60), (seconds, 1)):
        i = int(value // 1)
        whole += i * unit
        frac += (value - i) * unit
    whole_days = int(days // 1)
    frac += (days - whole_days) * 86400
    i = int(frac // 1)
    total_us = round((frac - i) * 1000000 + microseconds)
    carry, microseconds = divmod(total_us, 1000000)
    carry, seconds = divmod(whole + i + carry, 86400)
    return whole_days + carry, seconds, microseconds


# round(x, n) multiplies by 10 ** n: with single-precision floats (CircuitPython boards) that
# adds error instead of removing it, so normalized() skips it there.
_DOUBLE = 1.0 + 1e-12 != 1.0


def _round(x, ndigits):
    return round(x, ndigits) if _DOUBLE else x


def _check_ordinal(n):
    if not 1 <= n <= _MAXORDINAL:
        raise OverflowError("date value out of range")


def _is_datetime(d):
    return hasattr(d, "hour")


def _is_date(d):
    return hasattr(d, "toordinal") and hasattr(d, "year")


def _is_timedelta(d):
    return hasattr(d, "days") and hasattr(d, "seconds") and hasattr(d, "microseconds")


def _sign(x):
    return -1 if x < 0 else 1


class relativedelta:
    """
    The relativedelta type is designed to be applied to an existing datetime and
    can replace specific components of that datetime, or represents an interval
    of time.

    There are two different ways to build a relativedelta instance. The
    first one is passing it two date/datetime classes::

        relativedelta(datetime1, datetime2)

    The second one is passing it any number of the following keyword arguments::

        relativedelta(arg1=x,arg2=y,arg3=z...)

        year, month, day, hour, minute, second, microsecond:
            Absolute information (argument is singular); adding or subtracting a
            relativedelta with absolute information does not perform an arithmetic
            operation, but rather REPLACES the corresponding value in the
            original datetime with the value(s) in relativedelta.

        years, months, weeks, days, hours, minutes, seconds, microseconds:
            Relative information, may be negative (argument is plural); adding
            or subtracting a relativedelta with relative information performs
            the corresponding arithmetic operation on the original datetime value
            with the information in the relativedelta.

        weekday:
            One of the weekday instances (MO, TU, etc) available in the
            relativedelta module. These instances may receive a parameter N,
            specifying the Nth weekday, which could be positive or negative
            (like MO(+1) or MO(-2)). Not specifying it is the same as specifying
            +1. You can also use an integer, where 0=MO. This argument is always
            relative e.g. if the calculated date is already Monday, using MO(1)
            or MO(-1) won't change the day. To effectively make it absolute, use
            it in combination with the day argument (e.g. day=1, MO(1) for first
            Monday of the month).

        leapdays:
            Will add given days to the date found, if year is a leap
            year, and the date found is post 28 of february.

        yearday, nlyearday:
            Set the yearday or the non-leap year day (jump leap days).
            These are converted to day/month/leapdays information.

    For each argument the absolute form is applied first (by setting each attribute to that
    value) and then the relative form (by adding the value to the attribute). The order of
    attributes considered when this relativedelta is added to a datetime is: year, month,
    day, hours, minutes, seconds, microseconds. Finally, weekday is applied, using the rule
    described above. For example::

        >>> dt = datetime(2018, 4, 9, 13, 37, 0)
        >>> relativedelta(hours=25, day=1, weekday=MO(1)) + dt
        datetime.datetime(2018, 4, 2, 14, 37)

    First, the day is set to 1 (the first of the month), then 25 hours are added, to get to
    the 2nd day and 14th hour, finally the weekday is applied, but since the 2nd is already a
    Monday there is no effect.
    """

    def __init__(  # noqa: PLR0912, PLR0913, PLR0914, PLR0915, PLR0917 - dateutil's signature
        self,
        dt1=None,
        dt2=None,
        years=0,
        months=0,
        days=0,
        leapdays=0,
        weeks=0,
        hours=0,
        minutes=0,
        seconds=0,
        microseconds=0,
        year=None,
        month=None,
        day=None,
        weekday=None,
        yearday=None,
        nlyearday=None,
        hour=None,
        minute=None,
        second=None,
        microsecond=None,
    ):
        if dt1 and dt2:
            if not (_is_date(dt1) and _is_date(dt2)):
                raise TypeError("relativedelta only diffs datetime/date")

            # We allow two dates, or two datetimes, so we coerce them to be
            # of the same type
            is_dt1 = _is_datetime(dt1)
            if is_dt1 != _is_datetime(dt2):
                if not is_dt1:
                    dt1 = _datetime_for(dt1).fromordinal(dt1.toordinal())
                    is_dt1 = True
                else:
                    dt2 = _datetime_for(dt2).fromordinal(dt2.toordinal())

            self.years = 0
            self.months = 0
            self.days = 0
            self.leapdays = 0
            self.hours = 0
            self.minutes = 0
            self.seconds = 0
            self.microseconds = 0
            self.year = None
            self.month = None
            self.day = None
            self.weekday = None
            self.hour = None
            self.minute = None
            self.second = None
            self.microsecond = None
            self._has_time = 0

            # Get year / month delta between the two
            months = (dt1.year - dt2.year) * 12 + (dt1.month - dt2.month)
            self._set_months(months)

            # Remove the year/month delta so the timedelta is just well-defined
            # time units (seconds, days and microseconds)
            dtm = self._apply(dt2)

            # If we've overshot our target, make an adjustment
            if dt1 < dt2:
                increment = 1
                while dt1 > dtm:
                    months += increment
                    self._set_months(months)
                    dtm = self._apply(dt2)
            else:
                increment = -1
                while dt1 < dtm:
                    months += increment
                    self._set_months(months)
                    dtm = self._apply(dt2)

            # Get the timedelta between the "months-adjusted" date and dt1
            if is_dt1:
                delta = dt1 - dtm
                self.seconds = delta.seconds + delta.days * 86400
                self.microseconds = delta.microseconds
            else:
                # adafruit_datetime has no date - date
                self.seconds = (dt1.toordinal() - dtm.toordinal()) * 86400
                self.microseconds = 0
        else:
            # Check for non-integer values in integer-only quantities
            for x in (years, months):
                if x is not None and x != int(x):
                    raise ValueError(
                        "Non-integer years and months are ambiguous and not currently supported."
                    )

            # Relative information
            self.years = int(years)
            self.months = int(months)
            self.days = days + weeks * 7
            self.leapdays = leapdays
            self.hours = hours
            self.minutes = minutes
            self.seconds = seconds
            self.microseconds = microseconds

            # Absolute information
            self.year = year
            self.month = month
            self.day = day
            self.hour = hour
            self.minute = minute
            self.second = second
            self.microsecond = microsecond

            if isinstance(weekday, int):
                self.weekday = weekdays[weekday]
            else:
                self.weekday = weekday

            yday = 0
            if nlyearday:
                yday = nlyearday
            elif yearday:
                yday = yearday
                # Day 366 is December 32, clamped to December 31: no leap day to skip
                if 59 < yearday < 366:
                    self.leapdays = -1
            if yday:
                if yday > 366:
                    raise ValueError(f"invalid year day ({int(yday)})")
                month = 1
                while yday > _DAYS_BEFORE_MONTH[month] + _DAYS_IN_MONTH[month] + (month == 12):
                    month += 1
                self.month = month
                self.day = yday - _DAYS_BEFORE_MONTH[month]

        self._fix()

    def _fix(self):
        if abs(self.microseconds) > 999999:
            s = _sign(self.microseconds)
            div, mod = divmod(self.microseconds * s, 1000000)
            self.microseconds = mod * s
            self.seconds += div * s
        if abs(self.seconds) > 59:
            s = _sign(self.seconds)
            div, mod = divmod(self.seconds * s, 60)
            self.seconds = mod * s
            self.minutes += div * s
        if abs(self.minutes) > 59:
            s = _sign(self.minutes)
            div, mod = divmod(self.minutes * s, 60)
            self.minutes = mod * s
            self.hours += div * s
        if abs(self.hours) > 23:
            s = _sign(self.hours)
            div, mod = divmod(self.hours * s, 24)
            self.hours = mod * s
            self.days += div * s
        if abs(self.months) > 11:
            s = _sign(self.months)
            div, mod = divmod(self.months * s, 12)
            self.months = mod * s
            self.years += div * s
        has_time = self.hours or self.minutes or self.seconds or self.microseconds
        for value in (self.hour, self.minute, self.second, self.microsecond):
            if value is not None:
                has_time = True
        self._has_time = 1 if has_time else 0

    @property
    def weeks(self):
        """Whole weeks in ``days`` (truncated toward zero). Setting it keeps the remainder."""
        return int(self.days / 7.0)

    @weeks.setter
    def weeks(self, value):
        self.days = self.days - (self.weeks * 7) + value * 7

    def _set_months(self, months):
        self.months = months
        if abs(self.months) > 11:
            s = _sign(self.months)
            div, mod = divmod(self.months * s, 12)
            self.months = mod * s
            self.years = div * s
        else:
            self.years = 0

    def normalized(self):
        """
        Return a version of this object represented entirely using integer
        values for the relative attributes.

        >>> relativedelta(days=1.5, hours=2).normalized()
        relativedelta(days=+1, hours=+14)

        :return:
            Returns a :class:`relativedelta` object.
        """
        # Cascade remainders down (rounding each to roughly nearest microsecond)
        days = int(self.days)

        hours_f = _round(self.hours + 24 * (self.days - days), 11)
        hours = int(hours_f)

        minutes_f = _round(self.minutes + 60 * (hours_f - hours), 10)
        minutes = int(minutes_f)

        seconds_f = _round(self.seconds + 60 * (minutes_f - minutes), 8)
        seconds = int(seconds_f)

        microseconds = round(self.microseconds + 1e6 * (seconds_f - seconds))

        # Constructor carries overflow back up with call to _fix()
        return self._copy(days, hours, minutes, seconds, microseconds)

    def _copy(  # noqa: PLR0913, PLR0917 - every relative field
        self, days, hours, minutes, seconds, microseconds, years=None, months=None
    ):
        """A relativedelta with these relative fields and this one's other fields."""
        return type(self)(
            years=self.years if years is None else years,
            months=self.months if months is None else months,
            days=days,
            hours=hours,
            minutes=minutes,
            seconds=seconds,
            microseconds=microseconds,
            leapdays=self.leapdays,
            year=self.year,
            month=self.month,
            day=self.day,
            weekday=self.weekday,
            hour=self.hour,
            minute=self.minute,
            second=self.second,
            microsecond=self.microsecond,
        )

    def __add__(self, other):
        if isinstance(other, relativedelta):
            return type(self)(
                years=other.years + self.years,
                months=other.months + self.months,
                days=other.days + self.days,
                hours=other.hours + self.hours,
                minutes=other.minutes + self.minutes,
                seconds=other.seconds + self.seconds,
                microseconds=(other.microseconds + self.microseconds),
                leapdays=other.leapdays or self.leapdays,
                year=(other.year if other.year is not None else self.year),
                month=(other.month if other.month is not None else self.month),
                day=(other.day if other.day is not None else self.day),
                weekday=(other.weekday if other.weekday is not None else self.weekday),
                hour=(other.hour if other.hour is not None else self.hour),
                minute=(other.minute if other.minute is not None else self.minute),
                second=(other.second if other.second is not None else self.second),
                microsecond=(
                    other.microsecond if other.microsecond is not None else self.microsecond
                ),
            )
        if _is_date(other):
            return self._apply(other)
        if _is_timedelta(other):
            return self._copy(
                self.days + other.days,
                self.hours,
                self.minutes,
                self.seconds + other.seconds,
                self.microseconds + other.microseconds,
            )
        return NotImplemented

    def _apply(self, other):  # noqa: PLR0912, PLR0914, PLR0915 - one pass, kept in dateutil's order
        """``other`` (a date or datetime) with this delta applied, of ``other``'s type."""
        is_dt = _is_datetime(other)
        if self._has_time and not is_dt:
            other = _datetime_for(other).fromordinal(other.toordinal())
            is_dt = True
        year = (self.year or other.year) + self.years
        month = self.month or other.month
        if self.months:
            month += self.months
            if month > 12:
                year += 1
                month -= 12
            elif month < 1:
                year -= 1
                month += 12
        if not 1 <= month <= 12:
            raise ValueError(f"bad month number {month}; must be 1-12")
        day = min(_days_in_month(year, month), self.day or other.day)
        if not 1 <= year <= 9999:
            raise ValueError(f"year {year} is out of range")
        if day < 1:
            raise ValueError("day is out of range for month")
        days = self.days
        if self.leapdays and month > 2 and _isleap(year):
            days += self.leapdays
        ordinal = _ymd2ord(year, month, day)

        if is_dt:
            hour = other.hour if self.hour is None else self.hour
            minute = other.minute if self.minute is None else self.minute
            second = other.second if self.second is None else self.second
            microsecond = other.microsecond if self.microsecond is None else self.microsecond
            if not 0 <= hour <= 23:
                raise ValueError("hour must be in 0..23")
            if not 0 <= minute <= 59:
                raise ValueError("minute must be in 0..59")
            if not 0 <= second <= 59:
                raise ValueError("second must be in 0..59")
            if not 0 <= microsecond <= 999999:
                raise ValueError("microsecond must be in 0..999999")
            days, secs, microsecond = _split(
                days,
                self.hours + hour,
                self.minutes + minute,
                self.seconds + second,
                self.microseconds + microsecond,
            )
        else:
            # A date ignores the time part of the timedelta dateutil would add (_has_time is
            # false here, so only fractional days can leave one).
            days = _split(days, 0, 0, 0, 0)[0]
        ordinal += days
        _check_ordinal(ordinal)

        if self.weekday:
            weekday, nth = self.weekday.weekday, self.weekday.n or 1
            jumpdays = (abs(nth) - 1) * 7
            wd = (ordinal + 6) % 7
            if nth > 0:
                jumpdays += (7 - wd + weekday) % 7
            else:
                jumpdays += (wd - weekday) % 7
                jumpdays *= -1
            ordinal += jumpdays
            _check_ordinal(ordinal)

        y, m, d = _ord2ymd(ordinal)
        if is_dt:
            hour, secs = divmod(secs, 3600)
            minute, second = divmod(secs, 60)
            return type(other)(y, m, d, hour, minute, second, microsecond, other.tzinfo)
        return type(other)(y, m, d)

    def __radd__(self, other):
        return self.__add__(other)

    def __rsub__(self, other):
        return self.__neg__().__radd__(other)

    def __sub__(self, other):
        if not isinstance(other, relativedelta):
            return NotImplemented  # In case the other object defines __rsub__
        return type(self)(
            years=self.years - other.years,
            months=self.months - other.months,
            days=self.days - other.days,
            hours=self.hours - other.hours,
            minutes=self.minutes - other.minutes,
            seconds=self.seconds - other.seconds,
            microseconds=self.microseconds - other.microseconds,
            leapdays=self.leapdays or other.leapdays,
            year=(self.year if self.year is not None else other.year),
            month=(self.month if self.month is not None else other.month),
            day=(self.day if self.day is not None else other.day),
            weekday=(self.weekday if self.weekday is not None else other.weekday),
            hour=(self.hour if self.hour is not None else other.hour),
            minute=(self.minute if self.minute is not None else other.minute),
            second=(self.second if self.second is not None else other.second),
            microsecond=(self.microsecond if self.microsecond is not None else other.microsecond),
        )

    def __abs__(self):
        return self._copy(
            abs(self.days),
            abs(self.hours),
            abs(self.minutes),
            abs(self.seconds),
            abs(self.microseconds),
            abs(self.years),
            abs(self.months),
        )

    def __neg__(self):
        return self._copy(
            -self.days,
            -self.hours,
            -self.minutes,
            -self.seconds,
            -self.microseconds,
            -self.years,
            -self.months,
        )

    def __bool__(self):  # noqa: PLR0916 - dateutil's test, field by field
        return not (
            not self.years
            and not self.months
            and not self.days
            and not self.hours
            and not self.minutes
            and not self.seconds
            and not self.microseconds
            and not self.leapdays
            and self.year is None
            and self.month is None
            and self.day is None
            and self.weekday is None
            and self.hour is None
            and self.minute is None
            and self.second is None
            and self.microsecond is None
        )

    def __mul__(self, other):
        try:
            f = float(other)
        except TypeError:
            return NotImplemented

        return self._copy(
            int(self.days * f),
            int(self.hours * f),
            int(self.minutes * f),
            int(self.seconds * f),
            int(self.microseconds * f),
            int(self.years * f),
            int(self.months * f),
        )

    __rmul__ = __mul__

    def __eq__(self, other):
        if not isinstance(other, relativedelta):
            return NotImplemented
        if self.weekday or other.weekday:
            if not self.weekday or not other.weekday:
                return False
            if self.weekday.weekday != other.weekday.weekday:
                return False
            n1, n2 = self.weekday.n, other.weekday.n
            if n1 != n2 and not ((not n1 or n1 == 1) and (not n2 or n2 == 1)):
                return False
        return (
            self.years == other.years
            and self.months == other.months
            and self.days == other.days
            and self.hours == other.hours
            and self.minutes == other.minutes
            and self.seconds == other.seconds
            and self.microseconds == other.microseconds
            and self.leapdays == other.leapdays
            and self.year == other.year
            and self.month == other.month
            and self.day == other.day
            and self.hour == other.hour
            and self.minute == other.minute
            and self.second == other.second
            and self.microsecond == other.microsecond
        )

    def __ne__(self, other):
        eq = self.__eq__(other)
        if eq is NotImplemented:
            return eq
        return not eq

    def __hash__(self):
        return hash(
            (
                self.weekday,
                self.years,
                self.months,
                self.days,
                self.hours,
                self.minutes,
                self.seconds,
                self.microseconds,
                self.leapdays,
                self.year,
                self.month,
                self.day,
                self.hour,
                self.minute,
                self.second,
                self.microsecond,
            )
        )

    def __truediv__(self, other):
        try:
            reciprocal = 1 / float(other)
        except TypeError:
            return NotImplemented

        return self.__mul__(reciprocal)

    def __repr__(self):
        parts = []
        for attr in (
            "years",
            "months",
            "days",
            "leapdays",
            "hours",
            "minutes",
            "seconds",
            "microseconds",
        ):
            value = getattr(self, attr)
            if value:
                parts.append(f"{attr}={value:+g}")
        for attr in ("year", "month", "day", "weekday", "hour", "minute", "second", "microsecond"):
            value = getattr(self, attr)
            if value is not None:
                parts.append(f"{attr}={value!r}")
        return f"{type(self).__name__}({', '.join(parts)})"
