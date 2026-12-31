"""A made-up beat and made-up lines, to try the lights with no music at all."""
import time

import numpy as np

from lyrics import LyricsFollower, read_lrc
from moods import plan_moods
from styles import STYLES, switch_style

RATE = 48000
STYLE_TIME = 8                     # seconds for each style
LINE_TIME = 3                      # seconds for each line in the lyrics style
LINES = ["the sunshine is smiling at my teapot",
         "I kiss my darling teapot",
         "now the teapot is broken and I cry",
         "the moon looks at the soup at midnight",
         "seven teapots dance on the floor",
         "a spark, a flame, a hot little fire",
         "this is not a very happy soup",
         "green grass grows in the garden"]


def make_beat():
    """Two seconds of stereo that can repeat: a drum and a "singer" with pauses."""
    t = np.arange(2 * RATE) / RATE
    drum = 0.5 * np.sin(2 * np.pi * 60 * t) * np.exp(-(t % 0.5) * 12)
    note = np.where(t < 1, 440, 660)
    voice = 0.2 * (t % 1 < 0.7) * np.sin(2 * np.pi * note * t)
    return np.stack([drum + voice] * 2, axis=1)


class Demo:
    """Used in place of the microphone. Also moves on to the next style and line."""

    def __init__(self, analyzer, only=None):
        self.analyzer = analyzer
        self.styles = [only] if only else ["lyrics"] + STYLES[:-1]
        self.beat = make_beat()
        self.place = 0
        self.due = time.monotonic()
        self.turn = -1
        self.ends = 0.0
        # The same code as for a real song, but it is never started,
        # so it does not look for songs or use the internet
        self.follower = LyricsFollower(analyzer)
        timed = "\n".join(f"[00:{i * LINE_TIME:02}]{line}" for i, line in enumerate(LINES))
        self.follower.plan = plan_moods(read_lrc(timed))[0]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def next_style(self, now):
        self.turn += 1
        style = self.styles[self.turn % len(self.styles)]
        self.started = now
        self.ends = now + (LINE_TIME * len(LINES) if style == "lyrics" else STYLE_TIME)
        self.follower.shown = self.analyzer.mood_hue = None
        if self.turn == 0 or len(self.styles) > 1:
            switch_style(self.analyzer, style)

    def read(self, count):
        # Sleeping always takes a bit too long, so wait for a moment on the clock
        self.due = max(self.due + count / RATE, time.monotonic() - 0.1)
        time.sleep(max(self.due - time.monotonic(), 0))
        now = self.place / RATE
        if now >= self.ends:
            self.next_style(now)
        if self.analyzer.style == "lyrics":
            self.follower.follow(now - self.started)
        places = np.arange(self.place, self.place + count) % len(self.beat)
        self.place += count
        return self.beat[places], False
