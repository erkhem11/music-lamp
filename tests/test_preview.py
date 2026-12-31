"""The light in the Terminal and the demo."""
import io
import re
import sys
import unittest
from unittest import mock

import demo
import music_light
import preview
from arduino import packet
from moods import MOODS
from styles import STYLES, StyleAnalyzer
from tests.fakes import run_program

SHOWN = re.compile(r"\x1b\[48;2;(\d+);(\d+);(\d+)m")
NUMBERS = re.compile(r"red +(\d+)  green +(\d+)  blue +(\d+)")


def stop_after(count):
    """A sleep that takes no time, then acts like someone pressed Ctrl+C."""
    left = [count]

    def sleep(_):
        left[0] -= 1
        if left[0] < 0:
            raise KeyboardInterrupt
    return sleep


class Screen(unittest.TestCase):
    def setUp(self):
        for patch in (mock.patch.object(preview, "GAP", 0),     # draw every message
                      mock.patch.dict("os.environ", COLORTERM="truecolor", COLUMNS="100"),
                      mock.patch("subprocess.run", side_effect=AssertionError("offline")),
                      mock.patch("socket.socket", side_effect=AssertionError("offline"))):
            patch.start()
            self.addCleanup(patch.stop)

    def screen(self, *options, **settings):
        printed = io.StringIO()
        self.assertEqual(run_program(*options, printed=printed, **settings), b"")
        return printed.getvalue()


class SameColors(Screen):
    def test_preview_shows_the_numbers_the_arduino_gets(self):
        for options in ([], ["--smooth"], ["--style", "pulse"], ["--style", "lyrics"]):
            with self.subTest(options):
                sent = run_program("--fast", *options, mood_hue=0.93)
                text = self.screen("--preview", "--fast", *options, mood_hue=0.93)
                for shown in (SHOWN.findall(text), NUMBERS.findall(text)):
                    self.assertEqual(b"".join(packet(map(int, c)) for c in shown), sent)

    def test_older_terminals_get_the_nearest_color(self):
        with mock.patch.dict("os.environ", COLORTERM=""):
            for color, number in (((0, 0, 0), 16), ((254, 254, 254), 231), ((254, 0, 0), 196)):
                self.assertEqual(preview.paint(*color), f"\x1b[48;5;{number}m")


class ScreenText(Screen):
    def test_shows_style_and_mood(self):
        for options, hue, words in (([], None, "normal"), (["--smooth"], None, "smooth"),
                                    (["--style", "pulse"], None, "pulse"),
                                    (["--style", "lyrics"], MOODS["sad"][0], "lyrics: sad"),
                                    (["--style", "lyrics"], None, "lyrics: following the voice")):
            with self.subTest(words):
                self.assertIn("  " + words, self.screen("--preview", *options, mood_hue=hue))

    def test_terminal_is_normal_after_ctrl_c(self):
        before = sys.stdout
        for options in (["--preview"], ["--demo"], ["--preview", "--test"]):
            with self.subTest(options):
                text = self.screen(*options, sleep=stop_after(50))
                self.assertEqual(text.count(preview.HIDE_CURSOR), 1)
                self.assertTrue(text.endswith(
                    preview.NO_COLOR + preview.CLEAR + preview.SHOW_CURSOR))
                self.assertIs(sys.stdout, before)

    def test_terminal_is_normal_after_an_error(self):
        printed = io.StringIO()
        with self.assertRaises(ZeroDivisionError), mock.patch("sys.stdout", printed):
            with preview.Preview():
                1 / 0
        self.assertTrue(printed.getvalue().endswith(preview.SHOW_CURSOR))

    def test_line_fits_a_narrow_window(self):
        for columns in (10, 40, 100):
            with self.subTest(columns), mock.patch.dict("os.environ", COLUMNS=str(columns)):
                text = self.screen("--preview")
                for line in re.split(r"[\r\n]", re.sub(r"\x1b\[[?\d;]*[a-zA-Z]", "", text)):
                    if "Press Ctrl+C" not in line and "press Ctrl+C" not in line:
                        self.assertLess(len(line), columns)


class DemoMode(Screen):
    def full_round(self, *options):
        seconds = demo.LINE_TIME * len(demo.LINES) + demo.STYLE_TIME * 5
        return self.screen("--demo", *options,
                           sleep=stop_after(int(seconds * demo.RATE / StyleAnalyzer.HOP)))

    def test_shows_every_style_and_no_lines(self):
        text = self.full_round()
        self.assertEqual(re.findall(r"Style: (\w+)", text), ["lyrics"] + STYLES[:-1])
        for mood in ("happy", "love", "sad", "night", "party", "fire", "nature"):
            self.assertIn("lyrics: " + mood, text)
        for word in ("teapot", "soup", "garden"):
            self.assertNotIn(word, text)

    def test_can_stay_in_one_style(self):
        self.assertEqual(re.findall(r"Style: (\w+)", self.full_round("--style", "sunset")),
                         ["sunset"])

    def test_needs_no_sound_or_arduino_library(self):
        with mock.patch.dict(sys.modules, {"serial": None, "sounddevice": None}), \
                mock.patch("sys.argv", ["music_light.py", "--demo"]), \
                mock.patch("time.sleep", stop_after(20)), \
                mock.patch("sys.stdout", io.StringIO()) as printed:
            music_light.main()
        self.assertIn("Style: lyrics", printed.getvalue())

    def test_refuses_fast_lights_and_options_that_need_real_sound(self):
        with mock.patch("sys.stderr", io.StringIO()):
            for option in (["--fast"], ["--mic"], ["--smooth"], ["--song", "Nobody - Teapot"]):
                with self.subTest(option), self.assertRaises(SystemExit):
                    self.screen("--demo", *option)


if __name__ == "__main__":
    unittest.main()
