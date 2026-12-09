# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: MIT
"""
`adafruit_dateutil`
================================================================================

A subset of `python-dateutil <https://github.com/dateutil/dateutil>`_ for CircuitPython.

The package is empty on purpose: import only the submodules you use, to save RAM::

    from adafruit_dateutil.relativedelta import relativedelta, MO, TH
    from adafruit_dateutil.easter import easter

Submodules: :mod:`adafruit_dateutil.easter`, :mod:`adafruit_dateutil.relativedelta`,
:mod:`adafruit_dateutil.tz` (with its zone table ``zones.txt``),
:mod:`adafruit_dateutil.parser`, :mod:`adafruit_dateutil.rrule`,
:mod:`adafruit_dateutil.utils` (and the shared
:mod:`adafruit_dateutil._common`).

* Author(s): Tim Cocks (CircuitPython port);
             dateutil authors (python-dateutil)

Implementation Notes
--------------------

**Software and Dependencies:**

* Adafruit CircuitPython firmware for the supported boards (full builds; see the README):
  https://circuitpython.org/downloads

* Adafruit's datetime library: https://github.com/adafruit/Adafruit_CircuitPython_datetime
"""

__version__ = "0.0.0+auto.0"
__repo__ = "https://github.com/adafruit/Adafruit_CircuitPython_Dateutil.git"
