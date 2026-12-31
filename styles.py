"""The styles: one clean color at a time, moved by the beat, the voice or the words."""
import colorsys

import numpy as np

from sound import SILENCE

STYLES = ["flow", "pulse", "spectrum", "sunset", "voice", "lyrics"]
#  1 flow      colors drift slowly, light breathes with the song, soft beats
#  2 pulse     almost dark, then a new color on every beat
#  3 spectrum  deep sounds are red, bright sounds are blue and purple
#  4 sunset    only warm colors: purple, pink, red, orange
#  5 voice     follows the singing: glows with the voice, new color on a new line
#  6 lyrics    like voice, but the words pick the color (see moods.py)


def switch_style(analyzer, style):
    # Carry on from the nearest matching color, so nothing spins around
    analyzer.hue %= 1
    analyzer.hue_goal = analyzer.hue
    analyzer.style = style
    print("Style:", style)


class StyleAnalyzer:
    """One clean color at a time, moved by the beat and the loudness."""

    HOP = 512
    WINDOW = 2048
    SPEED = 1.0                    # color speed, 2 = twice as fast
    BEAT = 1.0                     # how strong the beats look, 0 to 1.5
    FADE_TIME = 0.35               # seconds a beat takes to fade
    VOICE_BEAT = 0.10              # how much the beat shows in the voice style, 0 = none
    VOICE_COLOR_TIME = 0.9         # seconds to blend colors in the voice style
    BALANCE = (1.0, 0.65, 0.8)     # red, green, blue strength of the LED

    def __init__(self, rate, style="flow"):
        self.style = style
        self.dt = self.HOP / rate
        self.window = np.hanning(self.WINDOW)
        self.freqs = np.fft.rfftfreq(self.WINDOW, 1 / rate)
        self.bass = (self.freqs >= 30) & (self.freqs < 160)
        self.audible = (self.freqs >= 60) & (self.freqs < 10000)
        self.history = np.zeros(self.WINDOW)
        self.mood_hue = None       # set by LyricsFollower
        self.clock = 0.0           # seconds of music heard
        self.quiet = 0.0
        self.sung = (self.freqs >= 250) & (self.freqs < 4000)
        self.side = np.zeros(self.WINDOW)
        self.recent = np.zeros((9, self.sung.sum()))
        self.voice_peak = 1e-4
        self.voice = 0.0
        self.voice_low, self.voice_high = 0.3, 0.7
        self.pitch = self.pitch_mean = 0.5
        self.pitch_spread = 0.05
        self.pause = 0.0
        self.old_bass = np.zeros(self.bass.sum())
        self.flux = np.zeros(int(1.5 / self.dt))
        self.since_beat = 9.0
        self.beats = 0
        self.beat_raw = self.beat = 0.0
        self.peak = 1e-4
        self.loud = 0.0
        self.tone = 0.5
        self.tone_now = self.tone_mean = 0.5
        self.tone_spread = 0.05
        self.hue = self.hue_goal = 0.6
        self.phase = 0.0
        self.brightness = 0.0

    def ease(self, now, goal, seconds):
        return now + (goal - now) * (1 - np.exp(-self.dt / seconds))

    def listen(self, mono):
        """Updates loudness, beat and tone. Returns False when it is silent."""
        self.history = np.concatenate([self.history[len(mono):], mono])
        rms = np.sqrt(np.mean(self.history ** 2))
        self.since_beat += self.dt
        self.beat_raw *= np.exp(-self.dt / self.FADE_TIME)
        playing = rms > SILENCE
        if playing:
            # A short gap belongs to the song, a long one means it was paused
            self.clock += self.dt + (self.quiet if self.quiet < 2 and self.clock else 0)
            self.quiet = 0.0
        else:
            self.quiet += self.dt

        if playing:
            self.peak = max(rms, self.peak * np.exp(-self.dt / 12), 1e-4)
            goal = np.clip(1 + 20 * np.log10(rms / self.peak) / 25, 0, 1)
            self.loud = self.ease(self.loud, goal, 0.12)

            spectrum = np.abs(np.fft.rfft(self.history * self.window))
            # A beat is a sudden rise in the bass, compared with the last 1.5 s
            bass = spectrum[self.bass] / (self.peak * self.WINDOW)
            rise = np.maximum(bass - self.old_bass, 0).sum()
            self.old_bass = bass
            limit = self.flux.mean() + 1.8 * self.flux.std() + 0.01
            if rise > limit and self.since_beat > 0.24:
                self.beat_raw = 1.0
                self.since_beat = 0.0
                self.beats += 1
            self.flux = np.roll(self.flux, -1)
            self.flux[-1] = rise

            # Tone: 0 = deep sound, 1 = bright sound, relative to this song
            power = spectrum[self.audible]
            center = (np.log2(self.freqs[self.audible]) * power).sum() / power.sum()
            tone = np.clip((center - 6) / 7, 0, 1)
            self.tone_now = self.ease(self.tone_now, tone, 0.15)
            self.tone_mean = self.ease(self.tone_mean, self.tone_now, 6)
            off = self.tone_now - self.tone_mean
            self.tone_spread = max(self.ease(self.tone_spread, abs(off), 6), 0.01)
            self.tone = np.clip(0.5 + off / (4 * self.tone_spread), 0, 1)
        else:
            self.loud = self.ease(self.loud, 0, 0.3)
        self.beat = self.ease(self.beat, self.beat_raw, 0.025)
        return playing

    def listen_voice(self, side):
        """Finds the singing. Returns True when a new line starts.

        Singers are usually in the middle of the stereo sound and hold their
        notes, so this removes the sides and anything short like drums.
        """
        self.side = np.concatenate([self.side[len(side):], side])
        middle = np.abs(np.fft.rfft(self.history * self.window))[self.sung]
        sides = np.abs(np.fft.rfft(self.side * self.window))[self.sung]
        self.recent = np.roll(self.recent, -1, axis=0)
        self.recent[-1] = np.maximum(middle - 1.5 * sides, 0)
        held = np.median(self.recent, axis=0)
        level = np.sqrt((held ** 2).sum()) / self.WINDOW

        self.voice_peak = max(level, self.voice_peak * np.exp(-self.dt / 15), 1e-5)
        goal = np.clip(1 + 20 * np.log10(max(level, 1e-9) / self.voice_peak) / 24, 0, 1)
        self.voice = self.ease(self.voice, goal, 0.10 if goal > self.voice else 0.40)

        # Pitch of the voice, compared with the rest of this song
        if level > 0.1 * self.voice_peak:
            notes = np.log2(self.freqs[self.sung])
            pitch = (notes * held ** 2).sum() / (held ** 2).sum()
            self.pitch_mean = self.ease(self.pitch_mean, pitch, 8) if self.pitch_mean > 1 else pitch
            off = pitch - self.pitch_mean
            self.pitch_spread = max(self.ease(self.pitch_spread, abs(off), 8), 0.05)
            self.pitch = self.ease(self.pitch, np.clip(0.5 + off / (4 * self.pitch_spread), 0, 1), 0.4)

        # A new line = the voice comes back after a short pause
        self.voice_low = min(self.voice, self.ease(self.voice_low, self.voice, 12))
        self.voice_high = max(self.voice, self.ease(self.voice_high, self.voice, 12))
        place = (self.voice - self.voice_low) / max(self.voice_high - self.voice_low, 0.15)
        if place < 0.45:
            self.pause += self.dt
        elif place > 0.65:
            new_line = self.pause > 0.15
            self.pause = 0.0
            return new_line
        return False

    def process(self, sound):
        # sound is mono, or stereo with one column per channel
        side = np.zeros(len(sound))
        if sound.ndim == 2:
            if sound.shape[1] == 2:
                side = (sound[:, 0] - sound[:, 1]) / 2
            sound = sound.mean(axis=1)
        mono = sound
        beats_before = self.beats
        playing = self.listen(mono)
        new_beat = self.beats > beats_before
        beat = self.beat * self.BEAT
        new_line = self.listen_voice(side)

        if self.style == "pulse":
            if new_beat:
                self.hue_goal += 0.17
            self.hue = self.ease(self.hue, self.hue_goal, 0.10)
            goal = 0.15 + 0.15 * self.loud + 0.70 * beat
        elif self.style == "spectrum":
            self.hue = self.ease(self.hue, 0.80 * self.tone, 0.15)
            goal = 0.20 + 0.45 * self.loud + 0.35 * beat
        elif self.style == "sunset":
            self.phase += self.dt * self.SPEED * (0.35 + 0.9 * self.loud + 1.5 * beat)
            self.hue = self.ease(self.hue, 0.94 + 0.13 * np.sin(self.phase), 0.2)
            goal = 0.30 + 0.35 * self.loud + 0.35 * beat
        elif self.style == "lyrics" and self.mood_hue is not None:
            wanted = self.mood_hue + 0.04 * (self.pitch - 0.5)
            step = (wanted - self.hue + 0.5) % 1 - 0.5      # shortest way around
            self.hue = self.ease(self.hue, self.hue + step, self.VOICE_COLOR_TIME)
            self.hue_goal = self.hue
            goal = 0.28 + 0.52 * self.voice + 0.10 * self.loud + self.VOICE_BEAT * self.beat
        elif self.style in ("voice", "lyrics"):
            if new_line:
                self.hue_goal += 0.13
            self.hue_goal += self.dt * self.SPEED * 0.012
            # Higher notes lean one way in color, lower notes the other way
            goal_hue = self.hue_goal + 0.14 * (self.pitch - 0.5)
            self.hue = self.ease(self.hue, goal_hue, self.VOICE_COLOR_TIME)
            goal = 0.28 + 0.52 * self.voice + 0.10 * self.loud + self.VOICE_BEAT * self.beat
        else:
            self.hue_goal += self.dt * self.SPEED * (0.02 + 0.05 * self.loud)
            if new_beat:
                self.hue_goal += 0.025 * self.SPEED
            self.hue = self.ease(self.hue, self.hue_goal, 0.3)
            goal = 0.30 + 0.35 * self.loud + 0.35 * beat

        if not playing:
            goal = 0.0
        rise = 0.12 if self.style in ("voice", "lyrics") else 0.02
        self.brightness = self.ease(self.brightness, min(goal, 1), rise if playing else 0.6)
        color = np.array(colorsys.hsv_to_rgb(self.hue % 1, 1, 1)) * self.BALANCE
        out = color * self.brightness ** 1.8 * 254
        return [int(v) for v in np.clip(np.round(out), 0, 254)]
