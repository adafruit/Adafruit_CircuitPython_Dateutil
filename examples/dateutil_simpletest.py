# SPDX-FileCopyrightText: 2017 Scott Shawcroft, written for Adafruit Industries
# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: Unlicense
"""US holidays for a year, from relativedelta rules and easter(). Works the same with
python-dateutil on desktop Python: change the imports to ``dateutil.relativedelta`` and
``dateutil.easter``, and ``adafruit_datetime`` to ``datetime``."""

from adafruit_datetime import date

from adafruit_dateutil.easter import easter
from adafruit_dateutil.relativedelta import MO, SU, TH, TU, relativedelta

YEAR = 2027

# Each rule is applied to January 1st. Put the relativedelta first (rd + date): that works on
# every CircuitPython build; date + rd needs reflected operators (full builds only).
RULES = (
    ("Martin Luther King Jr. Day", relativedelta(month=1, day=1, weekday=MO(+3))),
    ("Presidents' Day", relativedelta(month=2, day=1, weekday=MO(+3))),
    ("Mother's Day", relativedelta(month=5, day=1, weekday=SU(+2))),
    ("Memorial Day", relativedelta(month=5, day=31, weekday=MO(-1))),  # last Monday
    ("Labor Day", relativedelta(month=9, day=1, weekday=MO)),
    ("Election Day", relativedelta(month=11, day=2, weekday=TU)),  # Tuesday after 1st Monday
    ("Thanksgiving", relativedelta(month=11, day=1, weekday=TH(+4))),
)

jan1 = date(YEAR, 1, 1)
holidays = [(rule + jan1, name) for name, rule in RULES]
holidays.append((easter(YEAR), "Easter Sunday"))
holidays.append((relativedelta(days=-47) + easter(YEAR), "Mardi Gras"))
holidays.sort(key=lambda h: h[0].toordinal())

for day, name in holidays:
    print(day.isoformat(), name)

# How long until Christmas, in calendar terms
today = date(YEAR, 3, 14)
print("From", today, "to Christmas:", relativedelta(date(YEAR, 12, 25), today))
