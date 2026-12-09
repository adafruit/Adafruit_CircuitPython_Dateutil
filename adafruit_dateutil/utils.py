# SPDX-FileCopyrightText: 2003-2011 Gustavo Niemeyer
# SPDX-FileCopyrightText: 2012-2014 Tomi Pieviläinen
# SPDX-FileCopyrightText: 2014-2016 Yaron de Leeuw
# SPDX-FileCopyrightText: 2015- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""
`adafruit_dateutil.utils`
================================================================================

General convenience and utility functions for dealing with datetimes.

Port of ``dateutil/utils.py`` from python-dateutil 3.0.0. Works with ``adafruit_datetime``
(which has no ``abs(timedelta)``) as well as the standard ``datetime``.
"""

from . import _common

__all__ = ["today", "default_tzinfo", "within_delta"]


def today(tzinfo=None):
    """
    Returns a ``datetime`` representing the current day at midnight

    :param tzinfo:
        The time zone to attach (also used to determine the current day).

    :return:
        A ``datetime`` object representing the current day at midnight: an
        ``adafruit_datetime.datetime`` on CircuitPython, a ``datetime.datetime`` on CPython.

    With a ``tzinfo`` on CircuitPython, the board clock (``time.time()``) is taken to be UTC,
    as ``adafruit_ntp`` sets it by default, because ``adafruit_datetime`` cannot do
    ``datetime.now(tz)`` itself.
    """
    datetime = _common._classes()[1]
    try:
        dt = datetime.now(tzinfo)
    except NotImplementedError:
        # adafruit_datetime has no time.gmtime: read the clock as UTC, then convert
        dt = tzinfo.fromutc(datetime.now().replace(tzinfo=tzinfo))
    return datetime(dt.year, dt.month, dt.day, tzinfo=tzinfo)


def default_tzinfo(dt, tzinfo):
    """
    Sets the ``tzinfo`` parameter on naive datetimes only

    This is useful for example when you are provided a datetime that may have
    either an implicit or explicit time zone, such as when parsing a time zone
    string.

    :param dt:
        The datetime on which to replace the time zone

    :param tzinfo:
        The ``tzinfo`` subclass instance to assign to ``dt`` if (and only if) it is naive.

    :return:
        Returns an aware ``datetime``.
    """
    if dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=tzinfo)


def within_delta(dt1, dt2, delta):
    """
    Useful for comparing two datetimes that may have a negligible difference
    to be considered equal.
    """
    if delta.days < 0:  # abs(delta): a negative timedelta always has negative days
        delta = -delta
    difference = dt1 - dt2
    return -delta <= difference <= delta
