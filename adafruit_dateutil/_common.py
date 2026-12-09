# SPDX-FileCopyrightText: 2003-2011 Gustavo Niemeyer
# SPDX-FileCopyrightText: 2012-2014 Tomi Pieviläinen
# SPDX-FileCopyrightText: 2014-2016 Yaron de Leeuw
# SPDX-FileCopyrightText: 2015- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""
`adafruit_dateutil._common`
================================================================================

Code shared by the other modules: the :class:`weekday` type behind ``MO`` .. ``SU``, and
the choice of ``date``/``datetime`` classes for results that are not built from an input
object (``adafruit_datetime`` on CircuitPython, the standard ``datetime`` on CPython).

Port of ``dateutil/_common.py`` from python-dateutil 3.0.0.
"""

import sys

# Set by _classes() on first use; tests replace them to run on both backends.
_date_class = None
_datetime_class = None
_time_class = None


def _classes():
    """The ``(date, datetime)`` classes used when there is no input object to copy."""
    global _date_class, _datetime_class, _time_class  # noqa: PLW0603 - lazy: no RAM at import
    if _date_class is None:
        if sys.implementation.name == "circuitpython":
            import adafruit_datetime as mod  # noqa: PLC0415
        else:
            import datetime as mod  # noqa: PLC0415
        _date_class, _datetime_class, _time_class = mod.date, mod.datetime, mod.time
    return _date_class, _datetime_class


def _time_cls():
    """The ``time`` class that goes with :func:`_classes`."""
    _classes()
    return _time_class


def _datetime_for(d):
    """The ``datetime`` class from the same library as the date ``d``."""
    if sys.implementation.name != "circuitpython":
        import datetime  # noqa: PLC0415

        if isinstance(d, datetime.date):
            return datetime.datetime
    import adafruit_datetime  # noqa: PLC0415

    return adafruit_datetime.datetime


def _timedelta_for(d):
    """The ``timedelta`` class from the same library as the date/datetime ``d`` (or, for
    ``None``, from the library :func:`_classes` uses)."""
    cls = _classes()[0] if d is None else type(d)
    if sys.implementation.name != "circuitpython":
        import datetime  # noqa: PLC0415

        if issubclass(cls, datetime.date):
            return datetime.timedelta
    import adafruit_datetime  # noqa: PLC0415

    return adafruit_datetime.timedelta


# Proleptic Gregorian calendar arithmetic on plain ints (ordinal 1 = 0001-01-01), shared by
# relativedelta and rrule.
_DAYS_IN_MONTH = (0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
_DAYS_BEFORE_MONTH = (0, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
_MAXORDINAL = 3652059  # date(9999, 12, 31).toordinal()


def _isleap(year):
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def _days_in_month(year, month):
    if month == 2 and _isleap(year):
        return 29
    return _DAYS_IN_MONTH[month]


def _ymd2ord(year, month, day):
    y = year - 1
    return (
        y * 365
        + y // 4
        - y // 100
        + y // 400
        + _DAYS_BEFORE_MONTH[month]
        + (month > 2 and _isleap(year))
        + day
    )


def _ord2ymd(n):
    """(year, month, day) of a proleptic Gregorian ordinal (1 = 0001-01-01)."""
    n -= 1
    n400, n = divmod(n, 146097)
    year = n400 * 400 + 1
    n100, n = divmod(n, 36524)
    n4, n = divmod(n, 1461)
    n1, n = divmod(n, 365)
    year += n100 * 100 + n4 * 4 + n1
    if n1 == 4 or n100 == 4:
        return year - 1, 12, 31
    leap = n1 == 3 and (n4 != 24 or n100 == 3)
    month = (n + 50) >> 5
    preceding = _DAYS_BEFORE_MONTH[month] + (month > 2 and leap)
    if preceding > n:
        month -= 1
        preceding -= _DAYS_IN_MONTH[month] + (month == 2 and leap)
    return year, month, n - preceding + 1


class weekday:
    """A day of the week (0 = Monday .. 6 = Sunday), optionally with an occurrence ``n``:
    ``MO(+1)`` is the next (or same-day) Monday, ``FR(-1)`` the previous (or same-day) Friday.
    Calling an instance with ``n`` gives a new one with that ``n``.
    """

    __slots__ = ["weekday", "n"]

    def __init__(self, weekday, n=None):
        self.weekday = weekday
        self.n = n

    def __call__(self, n):
        if n == self.n:
            return self
        return type(self)(self.weekday, n)

    def __eq__(self, other):
        try:
            if self.weekday != other.weekday or self.n != other.n:
                return False
        except AttributeError:
            return False
        return True

    def __hash__(self):
        return hash((self.weekday, self.n))

    def __ne__(self, other):
        return not self == other

    def __repr__(self):
        s = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")[self.weekday]
        if not self.n:
            return s
        return f"{s}({self.n:+d})"
