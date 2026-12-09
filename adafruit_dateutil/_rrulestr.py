# SPDX-FileCopyrightText: 2003-2011 Gustavo Niemeyer
# SPDX-FileCopyrightText: 2012-2014 Tomi Pieviläinen
# SPDX-FileCopyrightText: 2014-2016 Yaron de Leeuw
# SPDX-FileCopyrightText: 2015- Paul Ganssle and the dateutil contributors
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: BSD-3-Clause
"""
`adafruit_dateutil._rrulestr`
================================================================================

The parser behind :func:`adafruit_dateutil.rrule.rrulestr`, in a module of its own so that
rules built in code do not pay its RAM (about 4 KB on a board). Port of ``_rrulestr`` from
``dateutil/rrule.py``, python-dateutil 3.0.0.
"""

from .rrule import _WEEKDAY_NAMES, FREQNAMES, rrule, rruleset, weekdays


def _parse_date(value, ignoretz):
    from .parser import isoparse  # noqa: PLC0415 - only for strings that hold dates

    dt = isoparse(value)
    if ignoretz and dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return dt


def _handle_int(rrkwargs, name, value, ignoretz):
    rrkwargs[name.lower()] = int(value)


def _handle_int_list(rrkwargs, name, value, ignoretz):
    rrkwargs[name.lower()] = [int(x) for x in value.split(",")]


def _handle_freq(rrkwargs, name, value, ignoretz):
    rrkwargs["freq"] = FREQNAMES.index(value)


def _handle_until(rrkwargs, name, value, ignoretz):
    try:
        rrkwargs["until"] = _parse_date(value, ignoretz)
    except ValueError:
        raise ValueError("invalid until date") from None


def _handle_wkst(rrkwargs, name, value, ignoretz):
    rrkwargs["wkst"] = _WEEKDAY_NAMES.index(value)


def _handle_byweekday(rrkwargs, name, value, ignoretz):
    """Two ways to specify this: +1MO or MO(+1)"""
    result = []
    for wday in value.split(","):
        if "(" in wday:
            # If it's of the form TH(+1), etc.
            splt = wday.split("(")
            w = splt[0]
            n = int(splt[1][:-1])
        elif wday:
            # If it's of the form +1MO
            for i in range(len(wday)):
                if wday[i] not in "+-0123456789":
                    break
            n = wday[:i] or None
            w = wday[i:]
            if n:
                n = int(n)
        else:
            raise ValueError("Invalid (empty) BYDAY specification.")
        result.append(weekdays[_WEEKDAY_NAMES.index(w)](n))
    rrkwargs["byweekday"] = result


_HANDLERS = {
    "INTERVAL": _handle_int,
    "COUNT": _handle_int,
    "BYSETPOS": _handle_int_list,
    "BYMONTH": _handle_int_list,
    "BYMONTHDAY": _handle_int_list,
    "BYYEARDAY": _handle_int_list,
    "BYEASTER": _handle_int_list,
    "BYWEEKNO": _handle_int_list,
    "BYHOUR": _handle_int_list,
    "BYMINUTE": _handle_int_list,
    "BYSECOND": _handle_int_list,
    "FREQ": _handle_freq,
    "UNTIL": _handle_until,
    "WKST": _handle_wkst,
    "BYWEEKDAY": _handle_byweekday,
    "BYDAY": _handle_byweekday,
}


def _parse_rfc_rrule(line, dtstart=None, cache=False, ignoretz=False):
    if line.find(":") != -1:
        name, value = line.split(":")
        if name != "RRULE":
            raise ValueError("unknown parameter name")
    else:
        value = line
    rrkwargs = {}
    for pair in value.split(";"):
        name, value = pair.split("=")  # noqa: PLW2901 - as in dateutil
        name = name.upper()
        value = value.upper()
        handler = _HANDLERS.get(name)
        if handler is None:
            raise ValueError(f"unknown parameter '{name}'")
        try:
            handler(rrkwargs, name, value, ignoretz)
        except (KeyError, ValueError):
            raise ValueError(f"invalid '{name}': {value}") from None
    return rrule(dtstart=dtstart, cache=cache, **rrkwargs)


def _tzid_names(s):
    """``{NAME.upper(): name}`` for every ``TZID=name:`` in ``s`` (dateutil's
    ``re.findall('TZID=(?P<name>[^:]+):', s)``)."""
    names = {}
    i = s.find("TZID=")
    while i != -1:
        j = s.find(":", i + 5)
        if j == -1:
            break
        if j > i + 5:
            name = s[i + 5 : j]
            names[name.upper()] = name
            i = s.find("TZID=", j + 1)
        else:
            i = s.find("TZID=", i + 1)
    return names


def _parse_date_value(date_value, parms, rule_tzids, ignoretz, tzids):
    datevals = []
    value_found = False
    tzid = None

    for parm in parms:
        if parm.startswith("TZID="):
            try:
                tzkey = rule_tzids[parm.split("TZID=")[-1]]
            except KeyError:
                continue
            if tzids is None:
                from .tz import gettz  # noqa: PLC0415 - only for strings with a TZID

                tzlookup = gettz
            elif callable(tzids):
                tzlookup = tzids
            else:
                tzlookup = getattr(tzids, "get", None)
                if tzlookup is None:
                    raise ValueError(f"tzids must be a callable, mapping, or None, not {tzids}")
            tzid = tzlookup(tzkey)
            continue

        # RFC 5445 3.8.2.4: The VALUE parameter is optional, but may be found only once.
        if parm not in {"VALUE=DATE-TIME", "VALUE=DATE"}:
            raise ValueError("unsupported parm: " + parm)
        if value_found:
            raise ValueError("Duplicate value parameter found in: " + parm)
        value_found = True

    for datestr in date_value.split(","):
        date = _parse_date(datestr, ignoretz)
        if tzid is not None:
            if date.tzinfo is None:
                date = date.replace(tzinfo=tzid)
            else:
                raise ValueError("DTSTART/EXDATE specifies multiple timezone")
        datevals.append(date)

    return datevals


def _splitlines(s):
    """``s.splitlines()`` for ``\\r\\n``, ``\\r`` and ``\\n`` (``str.splitlines`` is missing on
    some CircuitPython builds)."""
    return s.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def parse(s, dtstart, cache, unfold, forceset, compatible, ignoretz, tzids):
    """:func:`adafruit_dateutil.rrule.rrulestr` (all arguments but ``tzinfos``)."""
    if compatible:
        forceset = True
        unfold = True

    tzid_names = _tzid_names(s)
    s = s.upper()
    if not s.strip():
        raise ValueError("empty string")
    if unfold:
        lines = _splitlines(s)
        if lines and not lines[-1]:
            lines.pop()
        i = 0
        while i < len(lines):
            line = lines[i].rstrip()
            if not line:
                del lines[i]
            elif i > 0 and line[0] == " ":
                lines[i - 1] += line[1:]
                del lines[i]
            else:
                i += 1
    else:
        lines = s.split()
    if not forceset and len(lines) == 1 and (s.find(":") == -1 or s.startswith("RRULE:")):
        return _parse_rfc_rrule(lines[0], cache=cache, dtstart=dtstart, ignoretz=ignoretz)

    rrulevals = []
    rdatevals = []
    exrulevals = []
    exdatevals = []
    for line in lines:
        if not line:
            continue
        if line.find(":") == -1:
            name = "RRULE"
            value = line
        else:
            name, value = line.split(":", 1)
        parms = name.split(";")
        if not parms:
            raise ValueError("empty property name")
        name = parms[0]
        parms = parms[1:]
        if name == "RRULE":
            for parm in parms:
                if parm.startswith("X-"):
                    # Experimental random vendor features; safe to ignore
                    continue
                raise ValueError("unsupported RRULE parm: " + parm)
            rrulevals.append(value)
        elif name == "RDATE":
            for parm in parms:
                if parm != "VALUE=DATE-TIME":
                    raise ValueError("unsupported RDATE parm: " + parm)
            rdatevals.append(value)
        elif name == "EXRULE":
            if parms:
                raise ValueError("unsupported EXRULE parm: " + parms[0])
            exrulevals.append(value)
        elif name == "EXDATE":
            exdatevals.extend(_parse_date_value(value, parms, tzid_names, ignoretz, tzids))
        elif name == "DTSTART":
            dtvals = _parse_date_value(value, parms, tzid_names, ignoretz, tzids)
            if len(dtvals) != 1:
                raise ValueError("Multiple DTSTART values specified:" + value)
            dtstart = dtvals[0]
        else:
            raise ValueError("unsupported property: " + name)
    if forceset or len(rrulevals) > 1 or rdatevals or exrulevals or exdatevals:
        rset = rruleset(cache=cache)
        for value in rrulevals:
            rset.rrule(_parse_rfc_rrule(value, dtstart=dtstart, ignoretz=ignoretz))
        for value in rdatevals:
            for datestr in value.split(","):
                rset.rdate(_parse_date(datestr, ignoretz))
        for value in exrulevals:
            rset.exrule(_parse_rfc_rrule(value, dtstart=dtstart, ignoretz=ignoretz))
        for value in exdatevals:
            rset.exdate(value)
        if compatible and dtstart:
            rset.rdate(dtstart)
        return rset
    return _parse_rfc_rrule(rrulevals[0], dtstart=dtstart, cache=cache, ignoretz=ignoretz)
