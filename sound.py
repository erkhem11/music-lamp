"""The normal and smooth modes: turns sound into red, green and blue levels."""
import numpy as np

BLOCK = 1024                      # samples per update, about 45 updates a second
BANDS = [(30, 150), (300, 2000), (2000, 10000)]   # bass=red, mid=green, high=blue
SILENCE = 0.0005                  # below this level the light turns off
FADE = 0.80                       # 0.6 = snappy, 0.9 = smooth


class Analyzer:
    """Turns a block of audio into three light levels, 0 to 254."""

    def __init__(self, rate, fade=FADE):
        self.fade = fade
        self.window = np.hanning(BLOCK)
        freqs = np.fft.rfftfreq(BLOCK, 1 / rate)
        self.masks = [(freqs >= lo) & (freqs < hi) for lo, hi in BANDS]
        self.peak = np.full(3, 1e-6)
        self.level = np.zeros(3)

    def process(self, mono):
        if np.sqrt(np.mean(mono ** 2)) < SILENCE:
            target = np.zeros(3)
        else:
            spectrum = np.abs(np.fft.rfft(mono * self.window))
            energy = np.array([spectrum[m].max() for m in self.masks])
            # Remember the recent loudest value, so any volume works
            self.peak = np.maximum(energy, self.peak * 0.998)
            # Don't blow up a band that is almost empty
            reference = np.maximum(self.peak, self.peak.max() * 0.05)
            target = (energy / reference) ** 2     # squared = stronger beats
        # Jump up right away, fade down slowly
        self.level = np.maximum(target, self.level * self.fade)
        return [int(v) for v in np.clip(self.level * 254, 0, 254)]


class SmoothAnalyzer:
    """Color drifts with the mix of the song, brightness swells with the beat."""

    HOP = BLOCK // 2               # twice as many updates, so steps are smaller
    COLOR_TIME = 0.8               # seconds to blend to a new color
    RISE_TIME = 0.05               # seconds to get brighter
    FALL_TIME = 0.45               # seconds to get darker
    MIN_GLOW = 0.25                # brightness between beats, 0 to 1

    def __init__(self, rate):
        self.analyzer = Analyzer(rate, fade=0.94)
        self.history = np.zeros(BLOCK)
        self.color = np.zeros(3)
        self.brightness = 0.0
        self.dt = self.HOP / rate

    def ease(self, now, target, seconds):
        return now + (target - now) * (1 - np.exp(-self.dt / seconds))

    def process(self, mono):
        self.history = np.concatenate([self.history[len(mono):], mono])
        self.analyzer.process(self.history)
        level = self.analyzer.level
        if level.max() > 0.02:
            mix = level ** 1.5     # makes the strongest color stand out
            self.color = self.ease(self.color, mix / mix.max(), self.COLOR_TIME)
            beat = 0.7 * level[0] + 0.3 * level[1:].max()
            goal = self.MIN_GLOW + (1 - self.MIN_GLOW) * min(beat, 1)
        else:
            goal = 0.0             # silence: fade out
        seconds = self.RISE_TIME if goal > self.brightness else self.FALL_TIME
        self.brightness = self.ease(self.brightness, goal, seconds)
        color = self.color / max(self.color.max(), 1e-6)
        out = (color * self.brightness ** 1.5) * 254  # looks more even to the eye
        return [int(v) for v in np.clip(np.round(out), 0, 254)]
