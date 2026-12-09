# SPDX-FileCopyrightText: 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: MIT
"""easter, _common.weekday and utils against python-dateutil, on both datetime backends."""

import datetime as std

import pytest
from dateutil import _common as ref_common
from dateutil import easter as ref_easter
from dateutil import utils as ref_utils

from adafruit_dateutil import _common, easter, utils


# --- easter ------------------------------------------------------------------------------------
@pytest.mark.parametrize("method", [1, 2, 3])
def test_easter_every_year(backend, method):
    for year in range(1, 10000):
        try:
            want = ref_easter.easter(year, method)
        except ValueError:
            with pytest.raises(ValueError):
                easter.easter(year, method)
            continue
        got = easter.easter(year, method)
        assert type(got) is backend.date
        assert (got.year, got.month, got.day) == (want.year, want.month, want.day), year


@pytest.mark.parametrize(
    "year, western, orthodox, julian",
    [
        (2025, (4, 20), (4, 20), (4, 7)),
        (2026, (4, 5), (4, 12), (3, 30)),
        (2027, (3, 28), (5, 2), (4, 19)),
    ],
)
def test_easter_table(year, western, orthodox, julian):
    """The table in PLAN.md section 3.3."""
    for method, md in (
        (easter.EASTER_WESTERN, western),
        (easter.EASTER_ORTHODOX, orthodox),
        (easter.EASTER_JULIAN, julian),
    ):
        got = easter.easter(year, method)
        assert (got.month, got.day) == md
    assert easter.easter(year) == easter.easter(year, easter.EASTER_WESTERN)


@pytest.mark.parametrize("method", [0, 4, -1])
def test_easter_bad_method(method):
    with pytest.raises(ValueError, match="invalid method"):
        easter.easter(2026, method)
    with pytest.raises(ValueError, match="invalid method"):
        ref_easter.easter(2026, method)


def test_easter_constants():
    assert (easter.EASTER_JULIAN, easter.EASTER_ORTHODOX, easter.EASTER_WESTERN) == (
        ref_easter.EASTER_JULIAN,
        ref_easter.EASTER_ORTHODOX,
        ref_easter.EASTER_WESTERN,
    )
    assert sorted(easter.__all__) == sorted(ref_easter.__all__)


# --- _common.weekday ---------------------------------------------------------------------------
def test_weekday_objects():
    for wd in range(7):
        for n in (None, 0, 1, -1, 2, -5, 53):
            ours, ref = _common.weekday(wd, n), ref_common.weekday(wd, n)
            assert repr(ours) == repr(ref)
            assert hash(ours) == hash(ref)
            assert ours == _common.weekday(wd, n)
            assert not ours != _common.weekday(wd, n)  # noqa: SIM202 - testing __ne__
            assert ours != _common.weekday((wd + 1) % 7, n)
            assert ours != _common.weekday(wd, 7 if n is None else n + 1)
            assert ours != wd
            assert ours(n) is ours
            called = ours(3)
            assert (called.weekday, called.n) == (wd, 3)
            assert repr(called) == repr(ref(3))


# --- utils -------------------------------------------------------------------------------------
def test_today(backend):
    before = std.datetime.now()
    got = utils.today()
    after = std.datetime.now()
    assert type(got) is backend.datetime
    assert (got.hour, got.minute, got.second, got.microsecond) == (0, 0, 0, 0)
    assert got.tzinfo is None
    assert (got.year, got.month, got.day) in {
        (before.year, before.month, before.day),
        (after.year, after.month, after.day),
    }


def test_today_tz(backend):
    tz = backend.timezone(backend.timedelta(hours=-5))
    got = utils.today(tz)
    ref = ref_utils.today(std.timezone(std.timedelta(hours=-5)))
    assert got.tzinfo is tz
    assert (got.year, got.month, got.day, got.hour) == (ref.year, ref.month, ref.day, 0)


def test_default_tzinfo(backend):
    tz = backend.timezone(backend.timedelta(hours=-5))
    utc = backend.timezone.utc
    naive = backend.datetime(2014, 1, 1, 12, 30)
    aware = backend.datetime(2014, 1, 1, 12, 30, tzinfo=utc)
    assert utils.default_tzinfo(aware, tz) is aware
    got = utils.default_tzinfo(naive, tz)
    assert got.tzinfo is tz
    assert (got.year, got.hour, got.minute) == (2014, 12, 30)


@pytest.mark.parametrize("seconds", [0, 1, 59, 60, 61, 3600, -1, -60, -61])
@pytest.mark.parametrize("delta_s", [0, 60, -60, 1.5, -1.5, 86400 * 3])
def test_within_delta(backend, seconds, delta_s):
    base = (2026, 12, 8, 10, 0, 0)
    ref = ref_utils.within_delta(
        std.datetime(*base) + std.timedelta(seconds=seconds),
        std.datetime(*base),
        std.timedelta(seconds=delta_s),
    )
    got = utils.within_delta(
        backend.datetime(*base) + backend.timedelta(seconds=seconds),
        backend.datetime(*base),
        backend.timedelta(seconds=delta_s),
    )
    assert got == ref
