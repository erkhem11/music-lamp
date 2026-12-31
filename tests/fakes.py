"""Made-up sound and pretend hardware, so tests need no lamp, mic or internet."""
import io
import sys
import types
from contextlib import redirect_stdout
from unittest import mock

import numpy as np

import music_light

RATE = 48000


def made_up_song():
    """7 seconds of stereo: a drum, a "singer" with pauses, clicks and silence."""
    t = np.arange(7 * RATE) / RATE
    since_beat = t % 0.5
    drum = 0.5 * np.sin(2 * np.pi * 60 * t) * np.exp(-since_beat * 12)
    note = np.where(t % 2 < 1, 440, 660)
    singing = (t % 1) < 0.7
    voice = 0.2 * singing * (np.sin(2 * np.pi * note * t) + 0.5 * np.sin(4 * np.pi * note * t))
    click = 0.1 * np.sin(2 * np.pi * 6000 * t) * np.exp(-((t + 0.25) % 0.5) * 40)
    wide = 0.05 * np.sin(2 * np.pi * 900 * t)      # only in the sides, not the middle
    left, right = drum + voice + click + wide, drum + voice + click - wide
    sound = np.stack([left, right], axis=1)
    sound[(t >= 4) & (t < 5.2)] = 0                # silence, then the song goes on
    return sound.astype(np.float32)


class FakeSerial:
    """Remembers the bytes that would have gone to the Arduino."""

    port = "fake port"

    def __init__(self):
        self.sent = b""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def write(self, data):
        self.sent += data

    def flush(self):
        pass


class FakeStream:
    """Plays an array, then acts like someone pressed Ctrl+C."""

    def __init__(self, sound, clock):
        self.sound = sound
        self.clock = clock
        self.place = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, count):
        data = self.sound[self.place:self.place + count]
        self.place += count
        self.clock[0] += count / RATE
        if len(data) < count:
            raise KeyboardInterrupt
        return data, False


def run_program(*options, sound=None, mood_hue=None, sleep=None, printed=None):
    """Runs the whole program with pretend hardware. Returns the bytes it sent.

    What it prints goes to printed, a StringIO.
    """
    port = FakeSerial()
    sound = made_up_song() if sound is None else sound
    clock = [100.0]                # pretend seconds, moved by sleeping and listening

    def pretend_sleep(seconds):
        clock[0] += seconds
        if sleep:
            sleep(seconds)

    def query_devices(device=None, kind=None):
        return {"name": "fake input", "index": 0, "default_samplerate": float(RATE),
                "max_input_channels": sound.shape[1]}

    fake_audio = types.SimpleNamespace(query_devices=query_devices,
                                       InputStream=lambda **_: FakeStream(sound, clock))

    def fake_follower(analyzer, song=None):
        analyzer.mood_hue = mood_hue
        return mock.Mock()

    with mock.patch.dict(sys.modules, sounddevice=fake_audio), \
            mock.patch("serial.Serial", return_value=port), \
            mock.patch("time.sleep", pretend_sleep), \
            mock.patch("time.monotonic", lambda: clock[0]), \
            mock.patch("music_light.LyricsFollower", fake_follower), \
            mock.patch("sys.stdin", io.StringIO("")), \
            mock.patch("sys.argv", ["music_light.py", "--port", "fake", *options]), \
            redirect_stdout(printed or io.StringIO()):
        music_light.main()
    return port.sent
