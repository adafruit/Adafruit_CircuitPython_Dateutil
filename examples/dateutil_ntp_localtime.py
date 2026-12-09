# SPDX-FileCopyrightText: Copyright (c) 2026 Tim Cocks for Adafruit Industries
#
# SPDX-License-Identifier: Unlicense
"""Local time with correct daylight saving for any year: UTC from NTP, converted with a
time zone rule. Needs a board with native Wi-Fi (``wifi``) and, in ``settings.toml``::

    CIRCUITPY_WIFI_SSID = "..."
    CIRCUITPY_WIFI_PASSWORD = "..."
    TZ = "America/New_York"          # an IANA name, or a rule: "EST5EDT,M3.2.0,M11.1.0"

On boards with an AirLift co-processor (Fruit Jam, PyPortal...), make ``pool`` from the
``adafruit_esp32spi`` radio with ``adafruit_connection_manager.get_radio_socketpool(esp)``
instead. Where CircuitPython already manages the ESP32 (web workflow configured, so
``_airlift.active()`` is True, e.g. the Fruit Jam), make ``esp`` with
``adafruit_esp32spi.ESP_SPIcontrol()`` and no arguments: it shares the ESP32 and its Wi-Fi
connection with the core, through ``_airlift``. Otherwise pass the SPI bus and the
``ESP_CS``/``ESP_BUSY``/``ESP_RESET`` pins, and join the network with ``esp.connect_AP()``.
(``tests/board_ntp_airlift.py`` does both.)
"""

import time

import adafruit_connection_manager
import adafruit_ntp
import rtc
import wifi
from adafruit_datetime import datetime

from adafruit_dateutil import tz

pool = adafruit_connection_manager.get_radio_socketpool(wifi.radio)
ntp = adafruit_ntp.NTP(pool, tz_offset=0, cache_seconds=3600)
rtc.RTC().datetime = ntp.datetime  # keep the board clock in UTC

local_zone = tz.tzlocal()  # from TZ in settings.toml; UTC if there is none
print("Time zone:", getattr(local_zone, "key", None) or local_zone)

year = datetime.now().year
if getattr(local_zone, "hasdst", False):
    start, end = local_zone.transitions(year)
    print("DST in", year, "starts", start, "and ends", end, "(standard time)")

while True:
    now_utc = datetime.now().replace(tzinfo=tz.UTC)  # naive board time, which is UTC
    now = tz.convert(now_utc, local_zone)
    print(now.isoformat(), local_zone.tzname(now), "| UTC", now_utc.isoformat())
    time.sleep(10)
