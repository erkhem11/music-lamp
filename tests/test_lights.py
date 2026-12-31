"""The lights and the message to the Arduino."""
import json
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

import arduino
import moods
import sound as sound_file
import styles
from tests.fakes import RATE, made_up_song, run_program
from tests.record_lights import CASES, FILE, lights


def tone(hertz, seconds=1.0, loud=0.3):
    t = np.arange(int(seconds * RATE)) / RATE
    return loud * np.sin(2 * np.pi * hertz * t)


def play(analyzer, sound, block):
    """Returns the light levels for every full block of the sound."""
    return [analyzer.process(sound[i:i + block])
            for i in range(0, len(sound) - block + 1, block)]


class SameLights(unittest.TestCase):
    def test_every_mode_matches_the_recording(self):
        expected = json.loads(FILE.read_text())
        self.assertEqual(set(expected), set(CASES))
        for name in CASES:
            with self.subTest(name):
                now, before = bytes.fromhex(lights(name)), bytes.fromhex(expected[name])
                self.assertEqual(len(now), len(before))
                for i in range(0, len(now), 4):
                    self.assertEqual(list(now[i:i + 4]), list(before[i:i + 4]),
                                     f"message number {i // 4} changed")


class Message(unittest.TestCase):
    def test_start_byte_then_red_green_blue(self):
        self.assertEqual(arduino.packet([1, 2, 3]), bytes([255, 1, 2, 3]))

    def test_255_is_only_ever_the_start_byte(self):
        loud = np.clip(made_up_song() * 50, -1, 1)
        for options in ([], ["--smooth"], ["--style", "pulse"]):
            with self.subTest(options):
                sent = run_program("--fast", *options, sound=loud)
                self.assertEqual(len(sent) % 4, 0)
                self.assertEqual(set(sent[::4]), {255})
                for color in (1, 2, 3):
                    self.assertLessEqual(max(sent[color::4]), 254)

    def test_light_goes_off_at_ctrl_c(self):
        for options in ([], ["--fast"]):
            with self.subTest(options):
                self.assertEqual(run_program(*options)[-4:], bytes([255, 0, 0, 0]))

    def test_test_option_shows_red_green_blue(self):
        naps = []

        def sleep(seconds):
            naps.append(seconds)
            if len(naps) > 60:         # the first one waits for the Arduino
                raise KeyboardInterrupt

        sent = run_program("--test", "--fast", sleep=sleep)
        wanted = (arduino.packet([254, 0, 0]) * 20 + arduino.packet([0, 254, 0]) * 20
                  + arduino.packet([0, 0, 254]) * 20 + arduino.packet([0, 0, 0]))
        self.assertEqual(sent, wanted)


class Port(unittest.TestCase):
    def find(self, *ports):
        ports = [SimpleNamespace(device=d, description=text) for d, text in ports]
        with mock.patch("serial.tools.list_ports.comports", return_value=ports):
            return arduino.find_port()

    def test_finds_the_arduino(self):
        self.assertEqual(self.find(("/dev/cu.Bluetooth", None), ("/dev/cu.usbmodem1", None)),
                         "/dev/cu.usbmodem1")
        self.assertEqual(self.find(("COM3", "Arduino Mega 2560")), "COM3")

    def test_stops_when_there_is_no_arduino(self):
        with self.assertRaises(SystemExit):
            self.find(("/dev/cu.Bluetooth", None))


class NormalMode(unittest.TestCase):
    def test_deep_middle_and_high_sounds_are_red_green_and_blue(self):
        for hertz, strongest in ((60, 0), (1000, 1), (5000, 2)):
            with self.subTest(hertz=hertz):
                levels = play(sound_file.Analyzer(RATE), tone(hertz), sound_file.BLOCK)[-1]
                self.assertEqual(int(np.argmax(levels)), strongest)
                self.assertGreater(levels[strongest], 200)

    def test_silence_is_dark(self):
        silence = np.zeros(RATE)
        for analyzer, block in ((sound_file.Analyzer(RATE), sound_file.BLOCK),
                                (sound_file.SmoothAnalyzer(RATE), sound_file.SmoothAnalyzer.HOP),
                                (styles.StyleAnalyzer(RATE), styles.StyleAnalyzer.HOP)):
            with self.subTest(type(analyzer).__name__):
                self.assertEqual(set(map(tuple, play(analyzer, silence, block))), {(0, 0, 0)})

    def test_fades_to_dark_after_the_sound_stops(self):
        sound = np.concatenate([tone(60), np.zeros(RATE)])
        self.assertEqual(play(sound_file.Analyzer(RATE), sound, sound_file.BLOCK)[-1], [0, 0, 0])


class Styles(unittest.TestCase):
    def test_counts_the_beats(self):
        t = np.arange(4 * RATE) / RATE
        drum = 0.5 * np.sin(2 * np.pi * 60 * t) * np.exp(-(t % 0.5) * 12)
        analyzer = styles.StyleAnalyzer(RATE, "pulse")
        play(analyzer, drum, analyzer.HOP)
        self.assertEqual(analyzer.beats, 8)

    def test_mood_picks_the_color(self):
        for mood, strongest in (("angry", 0), ("nature", 1), ("sad", 2)):
            with self.subTest(mood):
                analyzer = styles.StyleAnalyzer(RATE, "lyrics")
                analyzer.mood_hue = moods.MOODS[mood][0]
                levels = play(analyzer, tone(440, 6), analyzer.HOP)[-1]
                self.assertEqual(int(np.argmax(levels)), strongest)

    def test_song_clock_keeps_short_gaps_and_skips_long_ones(self):
        for gap, wanted in ((1, 3), (4, 2)):
            with self.subTest(gap=gap):
                analyzer = styles.StyleAnalyzer(RATE)
                sound = np.concatenate([tone(440), np.zeros(gap * RATE), tone(440)])
                play(analyzer, sound, analyzer.HOP)
                self.assertAlmostEqual(analyzer.clock, wanted, delta=0.1)


if __name__ == "__main__":
    unittest.main()
