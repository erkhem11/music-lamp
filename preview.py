"""Shows the light in the Terminal instead of sending it to an Arduino."""
import os
import shutil
import sys
import threading
import time
from contextlib import redirect_stdout

from moods import mood_name
from sound import SmoothAnalyzer

GAP = 1 / 30                       # seconds between two drawings
OLD_GAP = 0.2                      # the same for older Terminals, see paint
WIDTH = 24                         # letters of color
CLEAR = "\r\x1b[K"                 # go to the start of the line and empty it
HIDE_CURSOR, SHOW_CURSOR, NO_COLOR = "\x1b[?25l", "\x1b[?25h", "\x1b[0m"


def full_color():
    return os.environ.get("COLORTERM") in ("truecolor", "24bit")


def paint(red, green, blue):
    """The Terminal code for a background color."""
    if full_color():
        return f"\x1b[48;2;{red};{green};{blue}m"
    # Older Terminals only know 6 steps per color, so take the nearest one.
    # A step is big enough to be a flash, so these Terminals are drawn only 5 times a second
    r, g, b = (0 if v < 48 else 1 if v < 115 else (v - 35) // 40 for v in (red, green, blue))
    return f"\x1b[48;5;{16 + 36 * r + 6 * g + b}m"


def describe(analyzer):
    if analyzer is None:
        return "test"
    if not hasattr(analyzer, "style"):
        return "smooth" if isinstance(analyzer, SmoothAnalyzer) else "normal"
    if analyzer.style != "lyrics":
        return analyzer.style
    return "lyrics: " + (mood_name(analyzer.mood_hue) or "following the voice")


class Preview:
    """Used in place of the Arduino's port, so it gets exactly the same messages."""

    def __init__(self):
        self.analyzer = None
        self.lock = threading.Lock()
        self.drawn = -9.0

    def __enter__(self):
        self.screen = sys.stdout
        self.messages = redirect_stdout(Messages(self))
        self.messages.__enter__()
        self.show(HIDE_CURSOR)
        return self

    def __exit__(self, *error):
        self.messages.__exit__(*error)
        self.show(NO_COLOR + CLEAR + SHOW_CURSOR)
        return False

    def show(self, text):
        with self.lock:
            self.screen.write(text)
            self.screen.flush()

    def write(self, message):
        now = time.monotonic()
        if now - self.drawn < (GAP if full_color() else OLD_GAP):
            return
        self.drawn = now
        _, red, green, blue = message
        words = f"  red {red:3}  green {green:3}  blue {blue:3}  {describe(self.analyzer)}"
        room = shutil.get_terminal_size().columns - 1      # a longer line would wrap
        self.show(CLEAR + paint(red, green, blue) + " " * min(WIDTH, room) + NO_COLOR
                  + words[:max(room - WIDTH, 0)])

    def flush(self):
        self.screen.flush()


class Messages:
    """Prints whole lines above the color, so the two don't mix."""

    def __init__(self, preview):
        self.preview = preview
        self.waiting = ""

    def write(self, text):
        *lines, self.waiting = (self.waiting + text).split("\n")
        for line in lines:
            self.preview.show(CLEAR + line + "\n")

    def flush(self):
        pass
