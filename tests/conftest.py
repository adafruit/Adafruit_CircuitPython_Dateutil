# SPDX-FileCopyrightText: 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: MIT
"""Test setup: run on CPython against both datetime backends, compared with python-dateutil.

* A ``micropython`` stub is injected so ``adafruit_datetime`` imports without Blinka.
* ``adafruit_datetime`` comes from a local clone: ``$ADAFRUIT_DATETIME_PATH``, else
  ``../Adafruit_CircuitPython_datetime`` next to this repo.
* The ``backend`` fixture runs a test once with the standard ``datetime`` module and once with
  ``adafruit_datetime``, and points ``adafruit_dateutil._common`` at that module's classes.
* The reference is the real ``dateutil`` package (python-dateutil 3.0.0 in ``~/agent_venv``).
"""

import os
import sys
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)

if "micropython" not in sys.modules:
    _stub = types.ModuleType("micropython")
    _stub.const = lambda x: x
    sys.modules["micropython"] = _stub

DATETIME_PATH = os.environ.get(
    "ADAFRUIT_DATETIME_PATH",
    os.path.join(REPO, "..", "Adafruit_CircuitPython_datetime"),
)
if os.path.isdir(DATETIME_PATH):
    sys.path.insert(1, os.path.abspath(DATETIME_PATH))


@pytest.fixture(params=["stdlib", "adafruit"])
def backend(request):
    """The datetime module (``datetime`` or ``adafruit_datetime``) a test should use."""
    from adafruit_dateutil import _common  # noqa: PLC0415 - after the sys.path setup above

    if request.param == "stdlib":
        import datetime as mod  # noqa: PLC0415
    else:
        mod = pytest.importorskip("adafruit_datetime")
    saved = _common._date_class, _common._datetime_class, _common._time_class
    _common._date_class, _common._datetime_class = mod.date, mod.datetime
    _common._time_class = mod.time
    yield mod
    _common._date_class, _common._datetime_class, _common._time_class = saved
