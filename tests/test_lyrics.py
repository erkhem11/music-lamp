"""Moods, timed lyrics and following a song. All lines here are made up."""
import io
import json
import subprocess
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest import mock

import lyrics
import moods
import music_light

LRC = "[ar:Nobody]\n[00:10.00] my happy little teapot\n[00:20.50] the teapot is not happy\n"


class Offline(unittest.TestCase):
    """Fails if a test tries to start curl or talk to the music apps."""

    def setUp(self):
        blocked = mock.patch("subprocess.run", side_effect=AssertionError("must stay offline"))
        blocked.start()
        self.addCleanup(blocked.stop)
        self.printed = io.StringIO()
        quiet = redirect_stdout(self.printed)
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)


class LineMood(Offline):
    def test_counts_the_moods_in_a_line(self):
        self.assertEqual(moods.line_moods("Kiss the teapot, darling, at midnight"),
                         {"love": 2, "night": 1})
        self.assertEqual(moods.line_moods("the teapot is on the table"), {})
        self.assertEqual(moods.line_moods(""), {})

    def test_every_mood_can_be_found(self):
        for mood, (_, words) in moods.MOODS.items():
            with self.subTest(mood):
                self.assertEqual(moods.line_moods(words.split()[0]), {mood: 1})

    def test_not_happy_is_sad(self):
        for line in ("I am not happy", "never so happy", "I don't smile", "I don\u2019t smile"):
            with self.subTest(line):
                self.assertEqual(moods.line_moods(line), {"sad": 1})

    def test_not_sad_is_hope(self):
        self.assertEqual(moods.line_moods("the teapot is not sad"), {"hope": 1})

    def test_not_reaches_three_words(self):
        self.assertEqual(moods.line_moods("not a very happy teapot"), {"sad": 1})
        self.assertEqual(moods.line_moods("not a very very happy teapot"), {"happy": 1})

    def test_not_stops_at_a_comma_or_but(self):
        for line in ("not today, happy teapot", "not big but happy", "Oh no! Happy teapot"):
            with self.subTest(line):
                self.assertEqual(moods.line_moods(line), {"happy": 1})
        self.assertEqual(moods.line_moods("not a button, not happy"), {"sad": 1})

    def test_moods_with_no_opposite_stay(self):
        self.assertEqual(moods.line_moods("teapots never dance"), {"party": 1})

    def test_word_endings(self):
        for word, mood in (("dancin'", "party"), ("hugs", None), ("kisses", "love"),
                           ("crying", "sad"), ("cried", "sad"), ("sunny", "happy"),
                           ("hopping", None), ("hoping", "hope"), ("begged", None)):
            with self.subTest(word):
                self.assertEqual(moods.word_mood(word), mood)


class TimedLyrics(Offline):
    def test_reads_times_and_skips_other_tags(self):
        self.assertEqual(lyrics.read_lrc(LRC), [(10.0, "my happy little teapot"),
                                               (20.5, "the teapot is not happy")])

    def test_one_line_sung_twice_is_sorted_by_time(self):
        self.assertEqual(lyrics.read_lrc("[01:05.5][00:03] tea\n[00:30.25] pot"),
                         [(3.0, "tea"), (30.25, "pot"), (65.5, "tea")])

    def test_text_without_times_gives_nothing(self):
        self.assertEqual(lyrics.read_lrc("just some words\n\n"), [])


class PlanMoods(Offline):
    def plan(self, *lines):
        plan, main = moods.plan_moods(list(enumerate(lines)))
        return [mood for _, mood in plan], main

    def test_unclear_lines_keep_the_mood_then_drift_back(self):
        planned, main = self.plan("love and love", "a teapot in the rain", "tea", "tea", "tea")
        self.assertEqual(main, "love")
        self.assertEqual(planned, ["love", "sad", "sad", "sad", "love"])

    def test_a_tie_goes_to_the_mood_of_the_whole_song(self):
        self.assertEqual(self.plan("rain kiss", "kiss")[0], ["love", "love"])

    def test_no_known_words(self):
        self.assertEqual(moods.plan_moods([(0, "tea"), (5, "pot")]), ([], None))
        self.assertEqual(moods.plan_moods([]), ([], None))


class FindLyrics(Offline):
    def search(self, *answers, title="Teapot", seconds=100):
        with mock.patch("lyrics.run", side_effect=answers) as run:
            return lyrics.find_lyrics(title, "Nobody", seconds), run

    def test_takes_the_closest_length(self):
        songs = [{"duration": 105, "syncedLyrics": "[00:01] far"},
                 {"duration": 101, "syncedLyrics": "[00:01] near"},
                 {"duration": 100, "syncedLyrics": None}]
        self.assertEqual(self.search(json.dumps(songs))[0], [(1.0, "near")])

    def test_removes_extras_from_the_title(self):
        song = json.dumps([{"duration": 100, "syncedLyrics": "[00:01] tea"}])
        for title in ("Teapot (feat. Somebody)", "Teapot - 2011 Remaster", "Teapot [Live]"):
            with self.subTest(title):
                run = self.search(song, title=title)[1]
                self.assertIn("track_name=Teapot", run.call_args.args)

    def test_nothing_found(self):
        wrong_length = json.dumps([{"duration": 300, "syncedLyrics": "[00:01] tea"}])
        for answer in ("", "[]", "not json", wrong_length):
            with self.subTest(answer):
                lines, run = self.search(answer, answer)
                self.assertEqual(lines, [])
                self.assertEqual(run.call_count, 2)     # exact search, then a wider one


class RunCommand(Offline):
    def test_a_failed_command_gives_empty_text(self):
        for problem in (OSError(), subprocess.TimeoutExpired("curl", 8)):
            with mock.patch("subprocess.run", side_effect=problem):
                self.assertEqual(lyrics.run("curl"), "")
        failed = SimpleNamespace(returncode=1, stdout="half an answer")
        with mock.patch("subprocess.run", return_value=failed):
            self.assertEqual(lyrics.run("curl"), "")


class NowPlaying(Offline):
    def ask(self, running, answer):
        def run(*command):
            if command[0] == "pgrep":
                return "123" if command[-1] == running else ""
            return answer
        with mock.patch("lyrics.run", run):
            return lyrics.now_playing()

    def test_spotify_gives_milliseconds_and_music_gives_seconds(self):
        self.assertEqual(self.ask("Spotify", "Teapot\nNobody\n100000\n12,5\n"),
                         ("Teapot", "Nobody", 100.0, 12.5))
        self.assertEqual(self.ask("Music", "Teapot\nNobody\n100.0\n12.5\n"),
                         ("Teapot", "Nobody", 100.0, 12.5))

    def test_nothing_playing(self):
        self.assertIsNone(self.ask("Spotify", "\n"))
        self.assertIsNone(self.ask(None, ""))


class Stop(Exception):
    pass


class Follower(Offline):
    def make(self, lines, song=None):
        find = mock.patch("lyrics.find_lyrics", return_value=lines)
        find.start()
        self.addCleanup(find.stop)
        self.analyzer = SimpleNamespace(style="lyrics", clock=0.0, mood_hue="old")
        return lyrics.LyricsFollower(self.analyzer, song)

    def loop(self, follower, rounds, song=None):
        """Runs the real loop for a few rounds, 0.05 pretend seconds each."""
        clock = [100.0]

        def sleep(seconds):
            clock[0] += seconds
            if clock[0] > 100 + rounds * 0.05 + 0.01:
                raise Stop

        with mock.patch("time.sleep", sleep), \
                mock.patch("time.monotonic", lambda: clock[0]), \
                mock.patch("lyrics.now_playing", return_value=song) as asked, \
                self.assertRaises(Stop):
            follower.run()
        return asked

    def test_color_changes_with_the_lines(self):
        follower = self.make(lyrics.read_lrc(LRC))
        follower.load("Teapot", "Nobody", 100)
        self.assertIsNone(self.analyzer.mood_hue)
        for seconds, mood in ((0, "happy"), (10, "happy"), (20.4, "happy"), (20.5, "sad")):
            with self.subTest(seconds=seconds):
                follower.follow(seconds)
                self.assertEqual(self.analyzer.mood_hue, moods.MOODS[mood][0])

    def test_no_lyrics_follows_the_voice(self):
        for lines, message in (([], "No synced lyrics found"),
                               ([(1.0, "tea")], "no words I know")):
            with self.subTest(message):
                follower = self.make(lines)
                follower.load("Teapot", "Nobody", 100)
                follower.follow(50)
                self.assertIsNone(self.analyzer.mood_hue)
                self.assertIn(message, self.printed.getvalue())

    def test_typed_song_uses_the_sound_clock(self):
        follower = self.make(lyrics.read_lrc(LRC), "Nobody - Teapot")
        self.assertEqual(follower.manual, ("Teapot", "Nobody"))
        self.analyzer.clock = 20.3             # colors come 0.3 s early
        self.loop(follower, 2)
        self.assertEqual(self.analyzer.mood_hue, moods.MOODS["sad"][0])

    def test_song_from_the_music_app(self):
        follower = self.make(lyrics.read_lrc(LRC))
        self.loop(follower, 3, song=("Teapot", "Nobody", 100.0, 30.0))
        self.assertEqual(follower.current, ("Teapot", "Nobody"))
        self.assertEqual(self.analyzer.mood_hue, moods.MOODS["sad"][0])

    def test_other_styles_never_look_for_a_song(self):
        follower = self.make([], "Nobody - Teapot")
        self.analyzer.style = "flow"
        self.assertEqual(self.loop(follower, 100).call_count, 0)
        lyrics.find_lyrics.assert_not_called()

    def test_asks_for_a_song_only_once(self):
        self.loop(self.make([]), 100)
        self.assertEqual(self.printed.getvalue().count("No song in the Spotify"), 1)


class Keys(Offline):
    def type(self, text):
        self.analyzer = SimpleNamespace(style="lyrics", clock=9.0, hue=2.25, hue_goal=5.0)
        self.follower = lyrics.LyricsFollower(self.analyzer)
        with mock.patch("sys.stdin", io.StringIO(text)):
            music_light.read_keys(self.analyzer, self.follower)

    def test_switch_style_by_number_or_name(self):
        for text, style in (("2\n", "pulse"), ("sunset\n", "sunset"), ("9\n", "lyrics")):
            with self.subTest(text):
                self.type(text)
                self.assertEqual(self.analyzer.style, style)
        self.type("1\n")
        self.assertEqual((self.analyzer.hue, self.analyzer.hue_goal), (0.25, 0.25))

    def test_move_lyrics_restart_and_new_song(self):
        self.type("+\n+\n-\n")
        self.assertEqual(self.follower.offset, 0.5)
        self.type("0\n")
        self.assertEqual(self.analyzer.clock, 0.0)
        self.type("Nobody - Teapot\n")
        self.assertEqual(self.follower.manual, ("Teapot", "Nobody"))


if __name__ == "__main__":
    unittest.main()
