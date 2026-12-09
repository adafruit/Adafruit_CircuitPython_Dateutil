Simple test
------------

Ensure your device works with this simple test.

.. literalinclude:: ../examples/dateutil_simpletest.py
    :caption: examples/dateutil_simpletest.py
    :linenos:

Local time from NTP
-------------------

UTC from an NTP server, shown as local time with the right daylight saving for the zone in
``settings.toml``.

.. literalinclude:: ../examples/dateutil_ntp_localtime.py
    :caption: examples/dateutil_ntp_localtime.py
    :linenos:

Recurring dates
---------------

Meetings on the 2nd Tuesday, bin day every other Monday, the last workday of the month, and a
rule read from iCalendar text.

.. literalinclude:: ../examples/dateutil_rrule.py
    :caption: examples/dateutil_rrule.py
    :linenos:
