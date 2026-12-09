Introduction
============


.. image:: https://readthedocs.org/projects/adafruit-circuitpython-dateutil/badge/?version=latest
    :target: https://docs.circuitpython.org/projects/dateutil/en/latest/
    :alt: Documentation Status


.. image:: https://raw.githubusercontent.com/adafruit/Adafruit_CircuitPython_Bundle/main/badges/adafruit_discord.svg
    :target: https://adafru.it/discord
    :alt: Discord


.. image:: https://github.com/adafruit/Adafruit_CircuitPython_Dateutil/workflows/Build%20CI/badge.svg
    :target: https://github.com/adafruit/Adafruit_CircuitPython_Dateutil/actions
    :alt: Build Status


.. image:: https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json
    :target: https://github.com/astral-sh/ruff
    :alt: Code Style: Ruff


A subset of `python-dateutil <https://dateutil.readthedocs.io/>`_ for CircuitPython:

* ``adafruit_dateutil.relativedelta``: calendar arithmetic such as "one month later",
  "the last Monday of May" or "the 4th Thursday of November", and the difference between two
  dates in years, months and days; the weekday objects ``MO`` ... ``SU``.
* ``adafruit_dateutil.easter``: the date of Easter (Western, Orthodox or Julian).
* ``adafruit_dateutil.utils``: ``today()``, ``default_tzinfo()``, ``within_delta()``.
* ``adafruit_dateutil.tz``: time zones with daylight saving for any year: ``gettz("Europe/London")``
  (about 600 IANA names, links such as ``US/Eastern`` included, from ``zones.txt``), POSIX rules such as
  ``tzstr("EST5EDT,M3.2.0,M11.1.0")``, ``tzoffset``, ``UTC``, ``tzlocal()`` (the ``TZ``
  setting in ``settings.toml``), ``convert()`` (in place of ``astimezone``) and the gap/fold
  helpers ``datetime_exists``, ``datetime_ambiguous``, ``resolve_imaginary``, ``enfold``.
* ``adafruit_dateutil.parser``: ISO-8601 parsing, ``isoparse()`` and ``isoparser``
  (``2027-03-14T15:09:26.5+01:00``, week dates ``2027-W10-7``, ordinal dates ``2027-073``).
* ``adafruit_dateutil.rrule``: recurrence rules from the iCalendar RFC 5545: ``rrule``
  ("the 2nd Tuesday of every month", "the last workday of the month", "every other Monday"),
  ``rruleset`` (rules plus dates, with exclusions) and ``rrulestr`` (``RRULE``/``DTSTART``/
  ``RDATE``/``EXDATE`` text).

The names, arguments and results are the same as python-dateutil's, so code written for
desktop Python runs unchanged after changing ``dateutil`` to ``adafruit_dateutil`` in the
imports. It works on ``adafruit_datetime`` objects and on the standard ``datetime`` objects
(Blinka/CPython), and returns the type it was given.

Each submodule is imported on its own (the package ``__init__`` is empty), so only what you
use takes RAM.

Differences from python-dateutil
--------------------------------

* Made for CircuitPython **full builds** (most boards except the smallest SAMD21 ones). Small
  builds lack ``NotImplemented``, reflected operators and ``abs()`` of objects; they are not
  tested.
* **Write** ``relativedelta(...) + d``, **not** ``d + relativedelta(...)``, in code that must
  run on every board: ``d + rd`` and ``d - rd`` rely on reflected operators
  (``__radd__``/``__rsub__``). They work on full builds and on CPython.
* Dates are calculated with integer day numbers instead of ``date.replace`` and ``timedelta``
  (``adafruit_datetime`` has neither for ``date``). Results are identical for whole numbers.
  Fractional days, hours etc. are rounded to the microsecond as ``timedelta`` does; on CPython
  about 1 in 200,000 arbitrary fractions comes out 1 µs different from dateutil. Boards have
  single-precision floats: fractions such as 1.5 or 0.25 are exact there, others are not.
* ``easter()`` and ``today()`` return ``adafruit_datetime`` objects on CircuitPython and
  standard ``datetime`` objects on CPython.
* ``today(tz)`` on CircuitPython takes the board clock to be UTC (as ``adafruit_ntp`` sets
  it), because ``adafruit_datetime`` cannot do ``datetime.now(tz)``.
* A bad month raises ``ValueError`` (dateutil: ``calendar.IllegalMonthError``, also a
  ``ValueError``). Non-integer absolute fields (``day=1.5``) are not warned about.

Time zones (``tz``):

* ``gettz(name)`` reads the zone's rule from ``adafruit_dateutil/zones.txt`` (17.0 KB, one
  line per zone, scanned a line at a time; made by ``tools/make_zones.py`` from tzdata
  **2026f**). A rule describes the zone's **current** law only, so times before the zone's last
  change of law can be wrong (for 2024-2040, 578 of 598 zones match their zoneinfo files in
  every year; the others changed law in 2024-2026, or, like Gaza and Casablanca, follow
  Ramadan, which no rule expresses). ``available_iana_timezones()`` lists the names in
  ``zones.txt``. ``tzfile``, ``tzical``, ``tzwin`` and ``tzrange`` are not included.
* ``tzstr`` takes every POSIX TZ string, including ``<+03>-3`` style names and transition
  times from -167 to +167 hours, which ``dateutil.tz.tzstr`` refuses or gets wrong, and answers
  like dateutil's ``tzfile`` (and ``zoneinfo``) does for the same rule. Following PEP 495, a
  wall time in a DST gap gets the offset from *before* the gap with ``fold=0``
  (``dateutil.tz.tzstr`` gives the one after). Malformed strings that ``dateutil.tz.tzstr``
  lets through (``M13.1.0``, a name without an offset) and its deprecated
  ``EST5EDT,4,0,6,7200,...`` form raise ``ValueError``. As in dateutil, ``GMT+3`` is 3 hours
  *ahead* unless ``posix_offset=True``, and ``EST5EDT`` without rules gets dateutil's
  April/October default rules.
* ``adafruit_datetime`` has no ``astimezone()`` and no ``tzname()``: use
  ``tz.convert(dt, zone)`` and ``dt.tzinfo.tzname(dt)``. It also takes whole-minute UTC
  offsets only (every real zone's are).
* ``tzlocal()`` is a function that reads ``TZ`` (an IANA name or a rule) from
  ``settings.toml`` / the environment, falling back to UTC; it raises ``ValueError`` if ``TZ``
  is not recognised. ``gettz()`` (no name) looks up ``TZ`` the same way but, as in dateutil,
  returns ``None`` instead of raising. The board clock is taken to be UTC,
  as ``adafruit_ntp`` sets it: ``tz.convert(datetime.now().replace(tzinfo=tz.UTC), tz.tzlocal())``.
* ``tzutc()`` makes a new object each time (use ``tz.UTC`` and compare zones with ``==``);
  ``gettz`` returns the same object for the same name. ``gettz("UTC")`` is the zone ``UTC``
  (rule ``UTC0``), equal in behaviour but not ``==`` to ``tz.UTC``, as in dateutil.
* On CPython the zones can be pickled and deep-copied (alone or in a ``datetime``); a zone from
  ``gettz`` comes back as the same object, and ``tzutc()`` as ``tz.UTC``.

Recurrence rules (``rrule``):

* The occurrences are ``datetime`` objects of the same library as ``dtstart`` (a ``date``
  start gives midnight ``datetime`` objects, as in dateutil).
* As in dateutil, a rule that can never match (``bymonth=2, bymonthday=30``, or a plain and an
  nth weekday together, which dateutil ANDs) keeps looking until year 9999 before it stops,
  even with ``until`` or ``count``: on a board that can take many minutes.
* ``cache=True`` keeps the occurrences in a list once an iteration has run to the end (dateutil
  also fills its cache while iterating). Rules and sets cannot be pickled.
* ``rrulestr`` reads ``DTSTART``, ``UNTIL``, ``RDATE`` and ``EXDATE`` values with ``isoparse``
  (iCalendar's ``19970902T090000``, ``...Z`` and ``19970902``, and ISO-8601 forms), not with the
  fuzzy ``parser.parse``; ``tzinfos`` is accepted but unused. ``TZID=`` names are looked up with
  ``tz.gettz`` (or the ``tzids`` mapping/callable).
* ``str(rule)`` writes 4-digit years (``DTSTART:07370108T...``); dateutil's ``strftime`` does
  not pad years before 1000 on Linux. As in dateutil, ``str()`` drops the time zone.
* On CircuitPython, the default ``wkst`` is ``adafruit_calendar.firstweekday()`` if
  ``adafruit_calendar`` has been imported, else Monday (on CPython it is
  ``calendar.firstweekday()``, as in dateutil). ``count`` together with ``until`` warns only
  where the ``warnings`` module exists.
* An nth weekday that cannot fall in the period (``FR(+20)`` with ``MONTHLY``) never matches;
  dateutil raises ``IndexError`` for some of them.
* RAM and speed (Fruit Jam, RP2350, ``.mpy``): importing ``rrule`` takes 12.8 KB, its masks
  (``bytes``, built on first use) 2.8 KB, and the ``rrulestr`` parser another 3.9 KB, loaded on
  the first ``rrulestr()`` call (``adafruit_datetime`` itself: 22 KB). dateutil's version keeps
  mask tuples of about 10 KB and builds a 366-entry list per period. An occurrence takes about
  1 ms (daily, weekly, monthly rules) to 5 ms (yearly rules with an nth weekday, week number or
  Easter); with an aware ``dtstart`` and an ``until`` in another zone (UTC, as the RFC asks)
  about 20 ms, because each candidate is compared through ``utcoffset()``.

ISO-8601 (``parser``):

* Only ``isoparse``/``isoparser``; the fuzzy ``parse()`` is not included.
* Fields must be plain ASCII digits. dateutil reads them with ``int()``, which also takes
  spaces, a sign or ``_`` (``"2027-0_-01"``, an offset of ``--1:30``), so a few malformed
  strings that dateutil accepts are refused here, and a string such as ``"2027083 2047"``
  that dateutil misreads as August 3rd is read here as the ordinal date March 24th.

Related libraries
-----------------

* `adafruit_calendar <https://github.com/adafruit/Adafruit_CircuitPython_Calendar>`_: the
  CPython ``calendar`` module (month grids, text and HTML calendars). ``rrule`` follows its
  ``firstweekday()`` for the default ``wkst``.
* `adafruit_ntp <https://github.com/adafruit/Adafruit_CircuitPython_NTP>`_: sets the board
  clock to UTC; ``tz`` turns that into local time (``examples/dateutil_ntp_localtime.py``).
* `tzdb <https://github.com/evindunn/CircuitPython_tzdb>`_ (community bundle) also gives
  time zones, with one module per zone holding a single year's transition dates (2022), which
  it moves to the year asked for. Transitions on a fixed weekday ("second Sunday of March")
  fall on other dates in other years, so its offsets can be a day or more off around the
  changes; ``tz`` computes them from each zone's rule for any year.


Dependencies
=============
This library depends on:

* `Adafruit CircuitPython <https://github.com/adafruit/circuitpython>`_
* `Adafruit CircuitPython datetime <https://github.com/adafruit/Adafruit_CircuitPython_datetime>`_

Please ensure all dependencies are available on the CircuitPython filesystem.
This is easily achieved by downloading
`the Adafruit library and driver bundle <https://circuitpython.org/libraries>`_
or individual libraries can be installed using
`circup <https://github.com/adafruit/circup>`_.



Installing from PyPI
=====================
.. note:: This library is not available on PyPI yet. Install documentation is included
   as a standard element. Stay tuned for PyPI availability!

On supported GNU/Linux systems like the Raspberry Pi, you can install the driver locally `from
PyPI <https://pypi.org/project/adafruit-circuitpython-dateutil/>`_.
To install for current user:

.. code-block:: shell

    pip3 install adafruit-circuitpython-dateutil

To install system-wide (this may be required in some cases):

.. code-block:: shell

    sudo pip3 install adafruit-circuitpython-dateutil

To install in a virtual environment in your current project:

.. code-block:: shell

    mkdir project-name && cd project-name
    python3 -m venv .venv
    source .venv/bin/activate
    pip3 install adafruit-circuitpython-dateutil

Installing to a Connected CircuitPython Device with Circup
==========================================================

Make sure that you have ``circup`` installed in your Python environment.
Install it with the following command if necessary:

.. code-block:: shell

    pip3 install circup

With ``circup`` installed and your CircuitPython device connected use the
following command to install:

.. code-block:: shell

    circup install adafruit_dateutil

Or the following command to update an existing version:

.. code-block:: shell

    circup update

Usage Example
=============

.. code-block:: python

    from adafruit_datetime import date
    from adafruit_dateutil.easter import easter
    from adafruit_dateutil.relativedelta import relativedelta, MO, TH

    year = 2027
    thanksgiving = relativedelta(month=11, day=1, weekday=TH(+4)) + date(year, 1, 1)
    memorial_day = relativedelta(month=5, day=31, weekday=MO(-1)) + date(year, 1, 1)
    print(thanksgiving, memorial_day, easter(year))  # 2027-11-25 2027-05-31 2027-03-28

    print(relativedelta(months=+1) + date(2027, 1, 31))  # 2027-02-28 (clamped)
    print(relativedelta(date(2027, 12, 25), date(2027, 3, 14)))  # months=+9, days=+11

    from adafruit_datetime import datetime
    from adafruit_dateutil import tz
    from adafruit_dateutil.parser import isoparse

    utc = isoparse("2027-03-14T15:09:26Z")
    print(tz.convert(utc, tz.gettz("America/New_York")))  # 2027-03-14 11:09:26-04:00
    print(tz.gettz("Europe/London").transitions(2027))  # BST: Mar 28 01:00 to Oct 31 01:00

    from adafruit_dateutil.rrule import rrule, MONTHLY, TU

    club = rrule(MONTHLY, byweekday=TU(+2), dtstart=datetime(2027, 1, 1, 19, 0), count=3)
    print(list(club))  # 2027-01-12 19:00, 2027-02-09 19:00, 2027-03-09 19:00

Testing
=======

``tests/`` runs on CPython with pytest and compares results with the real python-dateutil:
seeded random relativedeltas applied to random dates and datetimes (with and without
fixed-offset time zones), the ``relativedelta(dt1, dt2)`` form, all the operators, and
``easter()`` for every year 1-9999 with all three methods. Every test runs once with the
standard ``datetime`` and once with ``adafruit_datetime``, taken from
``../Adafruit_CircuitPython_datetime`` or ``$ADAFRUIT_DATETIME_PATH``; Blinka is not needed.

.. code-block:: shell

    pip3 install python-dateutil pytest
    python3 -m pytest tests

The ``tz`` tests compare with dateutil's ``tzfile`` and the standard ``zoneinfo`` reading the
system zoneinfo files: one zone per distinct rule, hourly within 48 h of every offset change in
2024-2040 (UTC to local with fold, and both folds of each wall time), and random rules (all
date forms, times to +-167 h, negative DST, years 1-9999) against ``tzfile`` reading a TZif file
that holds only the rule. ``tools/check_zones.py`` runs the full sweep over every zone (about a
minute) and writes ``tests/zone_exceptions.json`` (zones and years whose law changed). The
``parser`` tests are dateutil's own ``test_isoparser.py`` cases plus random strings compared
with ``dateutil.parser.isoparse``.

The ``rrule`` tests are dateutil's own ``test_rrule.py`` (``tests/test_rrule_dateutil.py``,
generated by ``tools/port_rrule_tests.py``, about 560 tests, without the pickling ones), seeded
random rules with every ``by*`` part compared with dateutil (``tests/test_rrule_random.py``:
occurrences, ``str()``, ``rrulestr(str())``, ``before``/``after``/``between``/``xafter``,
``rruleset``), and sweeps of every single ``bymonthday``/``byyearday``/``byweekno``/nth
weekday/``byeaster``/``bysetpos`` value (``tests/test_rrule_sweep.py``).
``tools/mutate_rrule.py`` plants bugs in ``rrule.py`` to check that the tests catch them.

``tests/board_smoke.py`` checks a board against ``tests/board_golden.json`` (made on CPython by
``tools/make_golden.py`` from python-dateutil); ``tests/board_smoke_tz.py`` does the same for
``tz`` and ``parser`` with ``tests/board_golden_tz.json`` (``tools/make_golden_tz.py``), and
``tests/board_smoke_rrule.py`` for ``rrule`` with ``tests/board_golden_rrule.json``
(``tools/make_golden_rrule.py``). See the docstrings at their tops. ``zones.txt`` must be copied
with the package.

Documentation
=============
API documentation for this library can be found on `Read the Docs <https://docs.circuitpython.org/projects/dateutil/en/latest/>`_.

For information on building library documentation, please check out
`this guide <https://learn.adafruit.com/creating-and-sharing-a-circuitpython-library/sharing-our-docs-on-readthedocs#sphinx-5-1>`_.

Contributing
============

Contributions are welcome! Please read our `Code of Conduct
<https://github.com/adafruit/Adafruit_CircuitPython_Dateutil/blob/HEAD/CODE_OF_CONDUCT.md>`_
before contributing to help this project stay welcoming.

License
=======
The modules in ``adafruit_dateutil/`` other than ``__init__.py`` are derived from
python-dateutil and are under its ``BSD-3-Clause`` licence; the rest of the repository is MIT.
See LICENSES/ for details.

Copyright (c) 2003-2011 Gustavo Niemeyer, (c) 2012-2014 Tomi Pieviläinen,
(c) 2014-2016 Yaron de Leeuw, (c) 2015- Paul Ganssle and the dateutil contributors.
