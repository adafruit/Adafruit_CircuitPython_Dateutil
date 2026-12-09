# SPDX-FileCopyrightText: 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: MIT
"""Reference comparisons for ``adafruit_dateutil.tz`` (used by ``test_tz.py`` and
``tools/check_zones.py``; CPython only).

References: dateutil's ``tzfile`` (python-dateutil 3.0.0) and the standard ``zoneinfo``, both
reading the system zoneinfo files, or a TZif file built in memory from a bare TZ string.
"""

import datetime
import io
import struct

import zoneinfo
from dateutil import tz as du_tz

UTC = datetime.timezone.utc
HOUR = datetime.timedelta(hours=1)
DAY = datetime.timedelta(days=1)


def make_tzif(rule):
    """A version-2 TZif file with no transitions, only the footer ``rule``."""
    abbr = b"UTC\x00"
    counts = struct.pack(">6l", 0, 0, 0, 0, 1, len(abbr))
    data = struct.pack(">lbb", 0, 0, 0) + abbr
    header = b"TZif2" + b"\x00" * 15
    return header + counts + data + header + counts + data + b"\n" + rule.encode() + b"\n"


def rule_refs(rule):
    """(dateutil tzfile, zoneinfo) zones for a bare TZ string."""
    data = make_tzif(rule)
    return du_tz.tzfile(io.BytesIO(data)), zoneinfo.ZoneInfo.from_file(io.BytesIO(data))


def utc_changes(ref, start, end):
    """UTC instants (naive, on the hour) in [start, end) where ``ref``'s offset changes."""
    out = []
    t = start
    prev = t.replace(tzinfo=UTC).astimezone(ref).utcoffset()
    while t < end:
        nxt = t + DAY
        off = nxt.replace(tzinfo=UTC).astimezone(ref).utcoffset()
        if off != prev:
            lo, hi = t, nxt  # the change is in (lo, hi]; transitions are on whole minutes
            while hi - lo > datetime.timedelta(minutes=1):
                mid = lo + (hi - lo) // 2
                mid = mid.replace(second=0, microsecond=0)
                if mid <= lo:
                    break
                if mid.replace(tzinfo=UTC).astimezone(ref).utcoffset() == prev:
                    lo = mid
                else:
                    hi = mid
            out.append(hi)
            prev = off
        t = nxt
    return out


def local_fields(dt):
    return (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


def compare_points(ours, refs, utc_points, check_dst=True):
    """Compare ``ours`` with each reference zone at the given naive UTC instants (as UTC
    instants and as the local wall times around them, with both folds). Returns a list of
    mismatch descriptions (empty when all agree)."""
    bad = []
    for u in utc_points:
        # UTC -> local
        mine = ours.fromutc(u.replace(tzinfo=ours))
        for name, ref in refs:
            theirs = u.replace(tzinfo=UTC).astimezone(ref)
            if (local_fields(mine), mine.fold) != (local_fields(theirs), theirs.fold):
                bad.append(("fromutc", name, u, mine, mine.fold, theirs, theirs.fold))
        # local wall times: the wall time this instant shows in each offset
        for wall in {
            (u + mine.utcoffset()).replace(tzinfo=None),
            (u + theirs.utcoffset()).replace(tzinfo=None),
        }:
            for fold in (0, 1):
                m = wall.replace(tzinfo=ours, fold=fold)
                for name, ref in refs:
                    r = wall.replace(tzinfo=ref, fold=fold)
                    got = (m.utcoffset(), m.tzname()) + ((m.dst(),) if check_dst else ())
                    exp = (r.utcoffset(), r.tzname()) + ((r.dst(),) if check_dst else ())
                    if got != exp:
                        bad.append(("wall", name, wall, fold, got, exp))
    return bad


def dense_points(changes, hours=48, step=HOUR):
    """Hourly UTC instants within ``hours`` of each change (minute-aligned changes add the
    instants one minute either side too)."""
    pts = set()
    for c in changes:
        t = c - datetime.timedelta(hours=hours)
        while t <= c + datetime.timedelta(hours=hours):
            pts.add(t)
            t += step
        pts.update((c - datetime.timedelta(minutes=1), c, c + datetime.timedelta(minutes=1)))
    return sorted(pts)
