"""Keeps the light at 3 flashes a second or less, for people with photosensitive epilepsy.

A flash is a rise and a fall (or a fall and a rise) of at least 10% of full brightness,
or of at least 6.25% of "redness", which is red minus green minus blue. So 4 flashes in
a second need a lot of change in that second. This allows less change than that.
"""
import time

import numpy as np

from arduino import packet

BRIGHTNESS = 0.5                   # most change in a second, 1 = from dark to full
RED = 0.3
LIMITS = np.array([BRIGHTNESS, BRIGHTNESS, BRIGHTNESS, RED] * 2)


def amounts(levels):
    """Red, green, blue and redness: first as the lamp's light, then as a screen's."""
    lamp = levels / 254
    screen = levels / 255          # a screen shows the same number much darker
    screen = np.where(screen < 0.04045, screen / 12.92, ((screen + 0.055) / 1.055) ** 2.4)
    return np.concatenate([[*light, max(light[0] - light[1] - light[2], 0)]
                           for light in (lamp, screen)])


class Calm:
    """Sits between the program and the light, and slows down the changes."""

    def __init__(self, light):
        self.light = light
        self.levels = np.zeros(3)
        self.last = time.monotonic()

    def write(self, message):
        now = time.monotonic()
        most = LIMITS * min(now - self.last, 0.1)
        self.last = now
        start = amounts(self.levels)
        way = np.array(list(message[1:])) - self.levels

        def allowed(part):
            return (np.abs(amounts(self.levels + way * part) - start) <= most).all()

        # Go as far towards the new color as allowed: halve the search 14 times
        part, too_far = (1.0, 1.0) if allowed(1.0) else (0.0, 1.0)
        for _ in range(14 if part < 1 else 0):
            middle = (part + too_far) / 2
            if allowed(middle):
                part = middle
            else:
                too_far = middle
        self.levels = self.levels + way * part
        self.light.write(packet(int(v) for v in np.round(self.levels)))
