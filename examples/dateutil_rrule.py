# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: Unlicense
"""Recurring dates with adafruit_dateutil.rrule: meetings, bin days, paydays and a schedule
read from iCalendar text (as it could be stored in a settings file)."""

from adafruit_datetime import date, datetime

from adafruit_dateutil.rrule import MONTHLY, TU, WEEKLY, rrule, rruleset, rrulestr

start = datetime(2027, 1, 1)

# The club meets on the 2nd Tuesday of every month at 19:00.
club = rrule(MONTHLY, byweekday=TU(+2), dtstart=datetime(2027, 1, 1, 19, 0), count=6)
print("Club meetings:", ", ".join(str(d.date()) for d in club))

# Bins go out every other Monday, starting Jan 4th.
bins = rrule(WEEKLY, interval=2, dtstart=date(2027, 1, 4))
print("Next bin day after Mar 10:", bins.after(datetime(2027, 3, 10)).date())

# Payday: the last workday of each month, but not on the company holiday.
pay = rruleset()
pay.rrule(rrule(MONTHLY, byweekday=(0, 1, 2, 3, 4), bysetpos=-1, dtstart=start, count=12))
pay.exdate(datetime(2027, 4, 30))  # paid the day before instead
pay.rdate(datetime(2027, 4, 29))
print("Paydays:", [str(d.date()) for d in pay][:6])

# The same kind of rule as text.
schedule = rrulestr("DTSTART:20270101T080000\nRRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;COUNT=5")
print("Gym:", [f"{d.month}/{d.day} {d.hour}:{d.minute:02d}" for d in schedule])
print("As text:", str(club).replace("\n", " "))
