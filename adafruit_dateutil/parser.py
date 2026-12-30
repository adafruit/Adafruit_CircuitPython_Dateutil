# SPDX-FileCopyrightText: 2003-2011 Gustavo Niemeyer
# SPDX-FileCopyrightText: 2012-2014 Tomi Pieviläinen
# SPDX-FileCopyrightText: 2014-2016 Yaron de Leeuw
# SPDX-FileCopyrightText: 2015- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""
`adafruit_dateutil.parser`
================================================================================

A parser for ISO-8601 strings: :func:`isoparse` and the :class:`isoparser` class.

Port of ``dateutil/parser/isoparser.py`` from python-dateutil 3.0.0, without regular
expressions. Results are ``adafruit_datetime`` objects on CircuitPython and
standard ``datetime`` objects on CPython.

Differences from dateutil:

* The fuzzy ``parse()``, ``parser`` and ``parserinfo`` are not included.
* Numbers must be plain ASCII digits: dateutil (through ``int()``) also lets through a few
  oddities such as a sign or ``_`` inside a field (``"2014-0_-01"``); this port refuses them.
* Offsets become :class:`adafruit_dateutil.tz.tzoffset` / :data:`~adafruit_dateutil.tz.UTC`
  objects, and :mod:`adafruit_dateutil.tz` is only imported for strings that carry one.
"""

from . import _common

__all__ = ["isoparse", "isoparser"]


def _ascii(str_in):
    """The input as a ``str``: streams are read, bytes decoded; non-ASCII is refused."""
    read = getattr(str_in, "read", None)
    if read is not None:
        str_in = read()
    if isinstance(str_in, (bytes, bytearray)):
        str_in = str_in.decode("ascii")
    for c in str_in:
        if ord(c) > 127:
            raise ValueError("ISO-8601 strings should contain only ASCII characters")
    return str_in


def _int(s, n):
    """``int(s)`` for exactly ``n`` ASCII digits; ValueError otherwise."""
    if len(s) != n:
        raise ValueError(f"Expected {n} digits, got {s!r}")
    for c in s:
        if not "0" <= c <= "9":
            raise ValueError(f"invalid literal for int(): {s!r}")
    return int(s)


class isoparser:
    def __init__(self, sep=None):
        """
        :param sep:
            A single character that separates date and time portions. If
            ``None``, the parser will accept any single character.
            For strict ISO-8601 adherence, pass ``'T'``.
        """
        if sep is not None:
            if len(sep) != 1 or ord(sep) >= 128 or sep in "0123456789":
                raise ValueError("Separator must be a single, non-numeric ASCII character")

        self._sep = sep

    def isoparse(self, dt_str):
        """
        Parse an ISO-8601 datetime string into a ``datetime``.

        An ISO-8601 datetime string consists of a date portion, followed
        optionally by a time portion - the date and time portions are separated
        by a single character separator, which is ``T`` in the official
        standard. Incomplete date formats (such as ``YYYY-MM``) may *not* be
        combined with a time portion.

        Supported date formats are:

        Common:

        - ``YYYY``
        - ``YYYY-MM``
        - ``YYYY-MM-DD`` or ``YYYYMMDD``

        Uncommon:

        - ``YYYY-Www`` or ``YYYYWww`` - ISO week (day defaults to 0)
        - ``YYYY-Www-D`` or ``YYYYWwwD`` - ISO week and day
        - ``YYYY-DDD`` or ``YYYYDDD`` - ordinal day of the year

        The ISO week and day numbering follows the same logic as
        :func:`datetime.date.isocalendar`.

        Supported time formats are:

        - ``hh``
        - ``hh:mm`` or ``hhmm``
        - ``hh:mm:ss`` or ``hhmmss``
        - ``hh:mm:ss.ssssss`` (Up to 6 sub-second digits)

        Midnight is a special case for ``hh``, as the standard supports both
        00:00 and 24:00 as a representation. The decimal separator can be
        either a dot or a comma.

        Supported time zone offset formats are:

        - ``Z`` (UTC)
        - ``±HH:MM``
        - ``±HHMM``
        - ``±HH``

        Offsets will be represented as :class:`adafruit_dateutil.tz.tzoffset` objects,
        with the exception of UTC, which will be represented as
        :class:`adafruit_dateutil.tz.tzutc`. Time zone offsets equivalent to UTC (such
        as ``+00:00``) will also be represented as :class:`adafruit_dateutil.tz.tzutc`.

        :param dt_str:
            A string, bytes or stream containing only an ISO-8601 datetime string

        :return:
            Returns a ``datetime`` representing the string.
            Unspecified components default to their lowest value.
        """
        dt_str = _ascii(dt_str)
        components, pos = self._parse_isodate(dt_str)

        if len(dt_str) > pos:
            if self._sep is None or dt_str[pos : pos + 1] == self._sep:
                components += self._parse_isotime(dt_str[pos + 1 :])
            else:
                raise ValueError("String contains unknown ISO components")

        datetime = _common._classes()[1]
        if len(components) > 3 and components[3] == 24:
            components[3] = 0
            day = datetime.fromordinal(datetime(*components[:3]).toordinal() + 1)
            components[:3] = [day.year, day.month, day.day]

        return datetime(*components)

    def parse_isodate(self, datestr):
        """
        Parse the date portion of an ISO string.

        :param datestr:
            The string portion of an ISO string, without a separator

        :return:
            Returns a ``date`` object
        """
        datestr = _ascii(datestr)
        components, pos = self._parse_isodate(datestr)
        if pos < len(datestr):
            raise ValueError(f"String contains unknown ISO components: {datestr!r}")
        return _common._classes()[0](*components)

    def parse_isotime(self, timestr):
        """
        Parse the time portion of an ISO string.

        :param timestr:
            The time portion of an ISO string, without a separator

        :return:
            Returns a ``time`` object
        """
        components = self._parse_isotime(_ascii(timestr))
        if components[0] == 24:
            components[0] = 0
        return _common._time_cls()(*components)

    def parse_tzstr(self, tzstr, zero_as_utc=True):
        """
        Parse a valid ISO time zone string.

        See :func:`isoparser.isoparse` for details on supported formats.

        :param tzstr:
            A string representing an ISO time zone offset

        :param zero_as_utc:
            Whether to return :class:`adafruit_dateutil.tz.tzutc` for zero-offset zones

        :return:
            Returns :class:`adafruit_dateutil.tz.tzoffset` for offsets and
            :class:`adafruit_dateutil.tz.tzutc` for ``Z`` and (if ``zero_as_utc`` is
            specified) offsets equivalent to UTC.
        """
        return self._parse_tzstr(_ascii(tzstr), zero_as_utc=zero_as_utc)

    # Constants
    _DATE_SEP = "-"
    _TIME_SEP = ":"

    def _parse_isodate(self, dt_str):
        try:
            return self._parse_isodate_common(dt_str)
        except ValueError:
            return self._parse_isodate_uncommon(dt_str)

    def _parse_isodate_common(self, dt_str):
        len_str = len(dt_str)
        components = [1, 1, 1]

        if len_str < 4:
            raise ValueError("ISO string too short")

        # Year
        components[0] = _int(dt_str[0:4], 4)
        pos = 4
        if pos >= len_str:
            return components, pos

        has_sep = dt_str[pos : pos + 1] == self._DATE_SEP
        if has_sep:
            pos += 1

        # Month
        if len_str - pos < 2:
            raise ValueError("Invalid common month")

        components[1] = _int(dt_str[pos : pos + 2], 2)
        pos += 2

        if pos >= len_str:
            if has_sep:
                return components, pos
            raise ValueError("Invalid ISO format")

        if has_sep:
            if dt_str[pos : pos + 1] != self._DATE_SEP:
                raise ValueError("Invalid separator in ISO string")
            pos += 1

        # Day
        if len_str - pos < 2:
            raise ValueError("Invalid common day")
        components[2] = _int(dt_str[pos : pos + 2], 2)
        return components, pos + 2

    def _parse_isodate_uncommon(self, dt_str):
        if len(dt_str) < 4:
            raise ValueError("ISO string too short")

        # All ISO formats start with the year
        year = _int(dt_str[0:4], 4)

        has_sep = dt_str[4:5] == self._DATE_SEP

        pos = 4 + has_sep  # Skip '-' if it's there
        if dt_str[pos : pos + 1] == "W":
            # YYYY-?Www-?D?
            pos += 1
            weekno = _int(dt_str[pos : pos + 2], 2)
            pos += 2

            dayno = 1
            if len(dt_str) > pos:
                if (dt_str[pos : pos + 1] == self._DATE_SEP) != has_sep:
                    raise ValueError("Inconsistent use of dash separator")

                pos += has_sep

                dayno = _int(dt_str[pos : pos + 1], 1)
                pos += 1

            base_date = self._calculate_weekdate(year, weekno, dayno)
        else:
            # YYYYDDD or YYYY-DDD
            if len(dt_str) - pos < 3:
                raise ValueError("Invalid ordinal day")

            ordinal_day = _int(dt_str[pos : pos + 3], 3)
            pos += 3

            leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
            if ordinal_day < 1 or ordinal_day > (365 + leap):
                raise ValueError(f"Invalid ordinal day {ordinal_day} for year {year}")

            date = _common._classes()[0]
            base_date = date.fromordinal(date(year, 1, 1).toordinal() + ordinal_day - 1)

        components = [base_date.year, base_date.month, base_date.day]
        return components, pos

    @staticmethod
    def _calculate_weekdate(year, week, day):
        """
        Calculate the day of corresponding to the ISO year-week-day calendar.

        This function is effectively the inverse of
        :func:`datetime.date.isocalendar`.

        :param year:
            The year in the ISO calendar

        :param week:
            The week in the ISO calendar - range is [1, 53]

        :param day:
            The day in the ISO calendar - range is [1 (MON), 7 (SUN)]

        :return:
            Returns a ``date``
        """
        if not 0 < week < 54:
            raise ValueError(f"Invalid week: {week}")

        if not 0 < day < 8:  # Range is 1-7
            raise ValueError(f"Invalid weekday: {day}")

        # Get week 1 for the specific year:
        date = _common._classes()[0]
        jan_4 = date(year, 1, 4)  # Week 1 always has January 4th in it
        week_1 = jan_4.toordinal() - jan_4.weekday()

        # Now add the specific number of weeks and days to get what we want
        week_offset = (week - 1) * 7 + (day - 1)
        return date.fromordinal(week_1 + week_offset)

    def _parse_isotime(self, timestr):  # noqa: PLR0912
        len_str = len(timestr)
        components = [0, 0, 0, 0, None]
        pos = 0
        comp = -1

        if len_str < 2:
            raise ValueError("ISO time too short")

        has_sep = False

        while pos < len_str and comp < 5:
            comp += 1

            if timestr[pos : pos + 1] in {"-", "+", "Z", "z"}:
                # Detect time zone boundary
                components[-1] = self._parse_tzstr(timestr[pos:])
                pos = len_str
                break

            if comp == 1 and timestr[pos : pos + 1] == self._TIME_SEP:
                has_sep = True
                pos += 1
            elif comp == 2 and has_sep:
                if timestr[pos : pos + 1] != self._TIME_SEP:
                    raise ValueError("Inconsistent use of colon separator")
                pos += 1

            if comp < 3:
                # Hour, minute, second
                components[comp] = _int(timestr[pos : pos + 2], 2)
                pos += 2

            if comp == 3:
                # Fraction of a second: [.,] then digits
                if timestr[pos : pos + 1] not in {".", ","}:
                    continue
                end = pos + 1
                while end < len_str and "0" <= timestr[end] <= "9":
                    end += 1
                if end == pos + 1:
                    continue
                us_str = timestr[pos + 1 : end][:6]  # Truncate to microseconds
                components[comp] = int(us_str) * 10 ** (6 - len(us_str))
                pos = end

        if pos < len_str:
            raise ValueError("Unused components in ISO string")

        if components[0] == 24:
            # Standard supports 00:00 and 24:00 as representations of midnight
            if any(component != 0 for component in components[1:4]):
                raise ValueError("Hour may only be 24 at 24:00:00.000")

        return components

    def _parse_tzstr(self, tzstr, zero_as_utc=True):
        from . import tz  # noqa: PLC0415 - only strings with an offset pay for tz

        if tzstr in {"Z", "z"}:
            return tz.UTC

        if len(tzstr) not in {3, 5, 6}:
            raise ValueError("Time zone offset must be 1, 3, 5 or 6 characters")

        if tzstr[0:1] == "-":
            mult = -1
        elif tzstr[0:1] == "+":
            mult = 1
        else:
            raise ValueError("Time zone offset requires sign")

        hours = _int(tzstr[1:3], 2)
        if len(tzstr) == 3:
            minutes = 0
        else:
            minutes = _int(tzstr[(4 if tzstr[3:4] == self._TIME_SEP else 3) :], 2)

        if zero_as_utc and hours == 0 and minutes == 0:
            return tz.UTC
        if minutes > 59:
            raise ValueError("Invalid minutes in time zone offset")

        if hours > 23:
            raise ValueError("Invalid hours in time zone offset")

        return tz.tzoffset(None, mult * (hours * 60 + minutes) * 60)


DEFAULT_ISOPARSER = isoparser()
isoparse = DEFAULT_ISOPARSER.isoparse
