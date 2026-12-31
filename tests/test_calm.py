"""Every mode stays at 3 flashes a second or less, unless you add --fast.

How a flash is counted here: a change starts at the last highest or lowest point and
counts when it is 10% of full brightness, or 6.25% of redness (red minus green minus
blue). Two changes in opposite directions are one flash, so 3 flashes are 6 changes.
Web rules (WCAG 2) use the same sizes, but allow flashes between two bright colors.
This counts them too. It checks brightness, redness and each color alone,
as the light of the lamp and as the light of a screen.
"""
import io
import unittest
from unittest import mock

import numpy as np

import calm
import demo
import preview
from arduino import packet
from music_light import WARNING
from styles import STYLES, StyleAnalyzer
from tests.fakes import RATE, FakeSerial, run_program
from tests.test_preview import SHOWN, Screen, stop_after

MODES = [[], ["--smooth"]] + [["--style", style] for style in STYLES]


def most_changes(values, times, size):
    """The most opposite changes inside any one second."""
    low = high = values[0]
    direction, found = 0, []
    for value, now in zip(values, times):
        low, high = min(low, value), max(high, value)
        if direction <= 0 and value - low >= size:
            direction, high = 1, value
            found.append(now)
        elif direction >= 0 and high - value >= size:
            direction, low = -1, value
            found.append(now)
        if direction > 0:
            low = high             # only a fall from the top matters now
        elif direction < 0:
            high = low
    return max((sum(start <= t < start + 1 for t in found) for start in found), default=0)


def flashes(colors, seconds):
    """The most flashes in any one second. seconds = time between two messages."""
    colors = np.array(colors, dtype=float)
    times = np.arange(len(colors)) * seconds
    most = 0
    lamp = colors / 254
    screen = colors / 255
    screen = np.where(screen < 0.04045, screen / 12.92, ((screen + 0.055) / 1.055) ** 2.4)
    for light in (lamp, screen):
        red, green, blue = light.T
        brightness = 0.2126 * red + 0.7152 * green + 0.0722 * blue
        for values in (brightness, red, green, blue):
            most = max(most, most_changes(values, times, 0.1))
        most = max(most, most_changes(np.maximum(red - green - blue, 0), times, 0.0625))
    return most / 2


def colors_in(sent):
    return [list(sent[i + 1:i + 4]) for i in range(0, len(sent), 4)]


def fast_beats(per_second, seconds=4):
    """Hard on and off sound, in the bass, the middle and the high part."""
    t = np.arange(seconds * RATE) / RATE
    sound = sum(0.3 * np.sin(2 * np.pi * hertz * t) for hertz in (60, 1000, 5000))
    sound = sound * (t * per_second % 1 < 0.5)
    return np.stack([sound, sound], axis=1).astype(np.float32)


class Counting(unittest.TestCase):
    def test_counts_flashes(self):
        for per_second in (1, 3, 5, 10):
            for color in ([254, 254, 254], [254, 0, 0], [0, 0, 254]):
                with self.subTest(per_second=per_second, color=color):
                    on = np.arange(300) * per_second // 50 % 2     # 100 messages a second
                    self.assertAlmostEqual(flashes(np.outer(on, color), 0.01), per_second,
                                           delta=0.5)

    def test_small_or_one_way_changes_are_no_flash(self):
        small = [[100 + 10 * (i % 2)] * 3 for i in range(200)]
        rising = [[i, i, i] for i in range(200)]
        self.assertEqual(flashes(small, 0.01), 0)
        self.assertEqual(flashes(rising, 0.01), 0.5)


class EveryMode(unittest.TestCase):
    def test_fast_beats(self):
        fast = {}
        for options in MODES:
            block = 1024 if not options else 512
            for per_second in (2, 4, 7, 12, 20):
                with self.subTest(options, per_second=per_second):
                    sound = fast_beats(per_second)
                    for speed in ([], ["--fast"]):
                        sent = run_program(*options, *speed, sound=sound)
                        colors = colors_in(sent)[:-1]      # without the off at Ctrl+C
                        count = flashes(colors, block / RATE)
                        if speed:
                            name = " ".join(options) or "normal"
                            fast[name] = max(fast.get(name, 0), count)
                        else:
                            self.assertLessEqual(count, 3)
                            self.assertGreater(np.max(colors), 20)     # not just dark
        # The test sound must be hard enough to matter
        self.assertGreater(fast["normal"], 3)
        self.assertGreater(fast["--style pulse"], 3)

    def test_test_option(self):
        sent = run_program("--test", sleep=stop_after(301))       # one full round
        colors = colors_in(sent)[:-1]
        self.assertLessEqual(flashes(colors, 0.05), 3)
        for color in ([254, 0, 0], [0, 254, 0], [0, 0, 254]):     # clear enough to check wires
            self.assertIn(color, colors)

    def test_old_calm_option_still_works(self):
        for options in MODES:
            with self.subTest(options):
                self.assertEqual(run_program(*options, "--calm"), run_program(*options))

    def test_calm_and_fast_together_are_refused(self):
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            run_program("--calm", "--fast")


class WorstCases(unittest.TestCase):
    def run_calm(self, colors, gaps):
        port, clock = FakeSerial(), [0.0]
        with mock.patch("time.monotonic", lambda: clock[0]):
            light = calm.Calm(port)
            for color, gap in zip(colors, gaps):
                clock[0] += gap
                light.write(packet(color))
        return colors_in(port.sent)

    def test_strobes(self):
        dark, white, red = [0, 0, 0], [254, 254, 254], [254, 0, 0]
        for one, two in ((dark, white), (dark, red), (red, [0, 0, 254]), (red, [0, 254, 0]),
                         (red, white), ([120, 0, 0], [180, 0, 0]), ([200, 200, 200], white)):
            for hold in (1, 5, 9, 12, 15, 20, 30, 50):     # messages, 100 a second
                with self.subTest(one=one, two=two, hold=hold):
                    colors = [two if i // hold % 2 else one for i in range(800)]
                    self.assertLessEqual(flashes(self.run_calm(colors, [0.01] * 800), 0.01), 3)

    def test_random_colors(self):
        numbers = np.random.default_rng(1)
        for hold in (1, 4, 10, 25):
            with self.subTest(hold=hold):
                colors = np.repeat(numbers.integers(0, 255, (1500 // hold, 3)), hold, axis=0)
                shown = self.run_calm(colors.tolist(), [0.01] * len(colors))
                self.assertLessEqual(flashes(shown, 0.01), 3)

    def test_messages_all_at_once_change_nothing(self):
        # After a pause many messages can come together. That must not make it faster
        shown = self.run_calm([[254, 0, 0], [0, 0, 254]] * 50, [0.0] * 100)
        self.assertEqual(shown, [[0, 0, 0]] * 100)

    def test_reaches_the_color_when_it_stays(self):
        self.assertEqual(self.run_calm([[254, 90, 3]] * 600, [0.01] * 600)[-1], [254, 90, 3])


class DemoAndWarning(Screen):
    def test_demo_is_always_calm(self):
        text = self.screen("--demo", sleep=stop_after(6400))       # a full round
        colors = [list(map(int, color)) for color in SHOWN.findall(text)][:-1]
        self.assertGreater(len(colors), 6000)
        self.assertGreater(np.max(colors), 80)
        self.assertLessEqual(flashes(colors, StyleAnalyzer.HOP / demo.RATE), 3)

    def test_older_terminals_are_drawn_slowly(self):
        with mock.patch.dict("os.environ", COLORTERM=""):
            text = self.screen("--preview")
        self.assertLessEqual(text.count("\x1b[48;5;"), 7 * 5 + 1)      # 7 seconds of sound
        self.assertGreater(1 / preview.OLD_GAP, 4)

    def test_warning_only_with_fast(self):
        for options, warned in ((["--fast"], True), (["--preview", "--fast"], True), ([], False),
                                (["--calm"], False), (["--preview"], False),
                                (["--demo"], False)):
            with self.subTest(options):
                printed = io.StringIO()
                run_program(*options, printed=printed, sleep=stop_after(50))
                self.assertEqual(WARNING in printed.getvalue(), warned)


if __name__ == "__main__":
    unittest.main()
