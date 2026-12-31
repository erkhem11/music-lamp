"""Listens to the laptop's audio and sends light levels to the Arduino.

Install:  python3 -m pip install numpy sounddevice pyserial
Run:      python3 music_light.py            (listens to BlackHole)
          python3 music_light.py --mic      (listens to the microphone)
          python3 music_light.py --style flow   (best looking, see STYLES below;
                                                 while it runs, type 1-6 + Enter to switch)
          python3 music_light.py --style lyrics
              colors follow the meaning of the words. Finds the song by itself in
              the Spotify and Apple Music apps. For YouTube and others, add
              --song "Artist - Title" and then play the song from the start.
          python3 music_light.py --smooth   (soft blending, for music_light_smooth.ino;
                                             add --mic to use the microphone)
          python3 music_light.py --test     (no audio, cycles red/green/blue)
          python3 music_light.py --list     (shows audio devices and ports)

Close the Arduino Serial Monitor first, or the port will be busy.
"""
import argparse
import colorsys
import json
import re
import subprocess
import sys
import threading
import time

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


STYLES = ["flow", "pulse", "spectrum", "sunset", "voice", "lyrics"]
#  1 flow      colors drift slowly, light breathes with the song, soft beats
#  2 pulse     almost dark, then a new color on every beat
#  3 spectrum  deep sounds are red, bright sounds are blue and purple
#  4 sunset    only warm colors: purple, pink, red, orange
#  5 voice     follows the singing: glows with the voice, new color on a new line
#  6 lyrics    like voice, but the words pick the color (see MOODS)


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


# Each mood has a color (0 red, 0.17 yellow, 0.33 green, 0.5 cyan, 0.67 blue,
# 0.83 purple-pink) and the words that point to it. Add your own words here.
MOODS = {
    "love": (0.93, "love lover heart kiss baby darling honey babe hold touch lips "
                   "arms beautiful forever marry adore romance sweet valentine mine"),
    "sad": (0.63, "sad cry tear lonely alone goodbye miss lost lose hurt pain broken "
                  "break sorry gone leave left regret empty cold rain blue grey gray "
                  "fall fade die death grave ache sorrow heartbreak heartbroken without"),
    "happy": (0.14, "happy smile laugh joy sun sunshine sunlight sunny shine summer gold "
                    "golden yellow good great wonderful fun bright morning celebrate"),
    "party": (0.83, "dance party club drink music beat dj floor tonight wild crazy jump "
                    "bass rock groove shake move purple neon weekend"),
    "angry": (0.0, "hate angry anger rage fight war blood kill enemy liar lie devil hell "
                   "scream burn gun bullet revenge evil monster red"),
    "fire": (0.055, "fire flame hot heat ember desert orange spark blaze"),
    "night": (0.72, "night dark darkness moon moonlight star midnight dream sleep shadow "
                    "ghost space galaxy silence"),
    "nature": (0.36, "green tree grass forest garden leaf grow earth field mountain "
                     "home peace spring river"),
    "hope": (0.50, "hope sky heaven angel fly wing free freedom ocean sea wave water "
                   "breathe believe light rise faith pray alive wind"),
}
NOT = {"not", "no", "never", "don't", "dont", "can't", "cant", "won't", "wont",
       "didn't", "ain't", "isn't", "without", "stop"}
OPPOSITE = {"love": "sad", "happy": "sad", "hope": "sad", "sad": "hope"}
SPECIAL = {"cried": "cry", "cries": "cry", "died": "die", "dying": "die", "lying": "lie",
           "dies": "die", "leaves": "leave", "leaving": "leave", "broke": "break",
           "flew": "fly", "flies": "fly", "hearts": "heart", "loving": "love",
           "smiling": "smile", "dancing": "dance", "burnt": "burn", "fell": "fall"}
WORD_MOOD = {word: mood for mood, (_, words) in MOODS.items() for word in words.split()}


def word_mood(word):
    word = SPECIAL.get(word, word)
    tries = [word]
    for ending in ("s", "es", "ed", "d", "in'", "in", "ing", "y"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            base = word[:-len(ending)]
            tries += [base, base + "e"]
            if base[-1] == base[-2]:
                tries.append(base[:-1])        # running -> run
    return next((WORD_MOOD[t] for t in tries if t in WORD_MOOD), None)


def line_moods(text):
    """Counts the moods in one line, so {"love": 2, "night": 1}."""
    words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]*)?", text.lower().replace("\u2019", "'"))
    found = {}
    for i, word in enumerate(words):
        mood = word_mood(word)
        if mood:
            if NOT & set(words[max(0, i - 2):i]):
                mood = OPPOSITE.get(mood, mood)
            found[mood] = found.get(mood, 0) + 1
    return found


def read_lrc(text):
    """Turns "[01:23.45] words" lines into a sorted list of (seconds, words)."""
    lines = []
    for row in text.splitlines():
        stamps = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", row)
        words = re.sub(r"\[[^\]]*\]", "", row).strip()
        lines += [(int(m) * 60 + float(sec), words) for m, sec in stamps]
    return sorted(lines)


def plan_moods(lines):
    """Gives every line a mood. Lines without clear words keep the last one."""
    totals = {}
    counts = [line_moods(words) for _, words in lines]
    for found in counts:
        for mood, n in found.items():
            totals[mood] = totals.get(mood, 0) + n
    if not totals:
        return [], None
    main = max(totals, key=totals.get)
    plan, mood, unclear = [], main, 0
    for (start, _), found in zip(lines, counts):
        if found:
            # On a tie, the mood that fits the whole song better wins
            mood = max(found, key=lambda m: (found[m], totals[m]))
            unclear = 0
        else:
            unclear += 1
            if unclear >= 3:
                mood = main                    # drift back to the song's own color
        plan.append((start, mood))
    return plan, main


def run(*command, timeout=8):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        return done.stdout if done.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def find_lyrics(title, artist, seconds):
    """Asks lrclib.net (free, no account) for time-synced lyrics."""
    clean = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", title)
    clean = re.sub(r"\s+-\s+.*(remaster|version|edit|mix|live|mono|stereo).*$", "", clean,
                   flags=re.I).strip() or title
    for fields in ([f"track_name={clean}", f"artist_name={artist}"], [f"q={artist} {clean}"]):
        command = ["curl", "-sfG", "-m", "15", "-A", "music-light (student hobby project)"]
        for field in fields:
            command += ["--data-urlencode", field]
        try:
            songs = json.loads(run(*command, "https://lrclib.net/api/search", timeout=20) or "[]")
        except ValueError:
            songs = []
        songs = [x for x in songs if x.get("syncedLyrics")]
        if seconds:
            songs = [x for x in songs if abs((x.get("duration") or 0) - seconds) < 8]
            songs.sort(key=lambda x: abs(x["duration"] - seconds))
        if songs:
            return read_lrc(songs[0]["syncedLyrics"])
    return []


def now_playing():
    """Song in the Spotify or Apple Music app: (title, artist, length, position)."""
    for app in ("Spotify", "Music"):
        if not run("pgrep", "-x", app):
            continue
        out = run("osascript", "-e", f"""tell application "{app}"
            if player state is not playing then return ""
            set t to current track
            return (name of t) & linefeed & (artist of t) & linefeed & \u00ac
                (duration of t) & linefeed & (player position)
            end tell""").strip().split("\n")
        if len(out) == 4:
            length, position = (float(x.replace(",", ".")) for x in out[2:])
            return out[0], out[1], length / 1000 if app == "Spotify" else length, position
    return None


class LyricsFollower(threading.Thread):
    """Finds the song and tells the light which mood is being sung."""

    EARLY = 0.3                    # start blending a little before the line

    def __init__(self, analyzer, song=None):
        super().__init__(daemon=True)
        self.analyzer = analyzer
        self.offset = 0.0
        self.current = None        # (title, artist)
        self.plan = []
        self.shown = None
        self.manual = None
        self.told = False
        if song:
            self.set_song(song)

    def set_song(self, text):
        artist, _, title = text.partition(" - ")
        self.manual = (title.strip(), artist.strip()) if title else (text.strip(), "")
        self.current = None
        self.offset = 0.0
        self.analyzer.clock = 0.0

    def load(self, title, artist, length):
        self.current, self.plan, self.shown = (title, artist), [], None
        self.analyzer.mood_hue = None
        print(f"Song: {title} - {artist}")
        lines = find_lyrics(title, artist, length)
        self.plan, main = plan_moods(lines)
        if self.plan:
            print(f"Lyrics found. Main mood: {main}")
        elif lines:
            print("Lyrics found, but no words I know. Following the voice instead.")
        else:
            print("No synced lyrics found. Following the voice instead.")

    def run(self):
        checked, position, playing = -9.0, 0.0, False
        while True:
            time.sleep(0.05)
            if self.analyzer.style != "lyrics":
                continue
            now = time.monotonic()
            if self.manual:
                if self.current != self.manual:
                    self.load(*self.manual, 0)
                seconds = self.analyzer.clock
            else:
                if now - checked > 2:
                    song = now_playing()
                    checked = now = time.monotonic()
                    playing = song is not None
                    if song:
                        position = song[3]
                        if song[:2] != self.current:
                            self.load(*song[:3])
                            checked = -9.0     # searching took time, look again
                            continue
                    elif not self.told and self.current is None:
                        self.told = True
                        print("No song in the Spotify or Music app. "
                              "Type Artist - Title and press Enter, then start the song.")
                if not playing:
                    continue
                seconds = position + now - checked
            self.follow(seconds + self.offset + self.EARLY)

    def follow(self, seconds):
        if not self.plan:
            return
        index = sum(start <= seconds for start, _ in self.plan) - 1
        if index == self.shown:
            return
        self.shown = index
        mood = self.plan[max(index, 0)][1]
        if self.analyzer.mood_hue == MOODS[mood][0]:
            return
        self.analyzer.mood_hue = MOODS[mood][0]
        print(f"  {int(max(seconds, 0)) // 60}:{int(max(seconds, 0)) % 60:02d}  {mood}")


def read_keys(analyzer, follower):
    """Reads what you type while the music plays (press Enter after it).

    1 to 6            switch style
    + or -            lyrics colors come 0.5 s earlier or later
    0                 the song starts from the beginning now (only with --song)
    Artist - Title    use this song for the lyrics
    """
    for line in sys.stdin:
        text = line.strip()
        choice = str(STYLES.index(text) + 1) if text in STYLES else text
        if choice in ("+", "-"):
            follower.offset += 0.5 if choice == "+" else -0.5
            print(f"Lyrics moved to {follower.offset:+.1f} s")
        elif choice == "0":
            analyzer.clock = 0.0
        elif " - " in choice:
            follower.set_song(choice)
        elif choice in [str(n) for n in range(1, len(STYLES) + 1)]:
            # Carry on from the nearest matching color, so nothing spins around
            analyzer.hue %= 1
            analyzer.hue_goal = analyzer.hue
            analyzer.style = STYLES[int(choice) - 1]
            print("Style:", analyzer.style)


def packet(levels):
    return bytes([255, *levels])   # 255 marks the start, levels stop at 254


def find_port():
    from serial.tools import list_ports
    for p in list_ports.comports():
        name = p.device.lower()
        if any(k in name for k in ("usbmodem", "usbserial", "ttyacm", "ttyusb")):
            return p.device
        if "arduino" in (p.description or "").lower() or "CH340" in (p.description or ""):
            return p.device
    sys.exit("No Arduino found. Plug it in, or pass --port (see --list).")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--device", default="BlackHole", help="audio input name")
    ap.add_argument("--mic", action="store_true")
    ap.add_argument("--style", choices=STYLES)
    ap.add_argument("--song", help='"Artist - Title", for the lyrics style')
    ap.add_argument("--smooth", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.song:
        args.style = "lyrics"

    if args.list:
        import sounddevice as sd
        from serial.tools import list_ports
        print(sd.query_devices())
        for p in list_ports.comports():
            print(p.device, "-", p.description)
        return

    import serial
    with serial.Serial(args.port or find_port(), 115200) as ser:
        print("Connected to", ser.port)
        time.sleep(2)              # the Mega restarts when the port opens
        try:
            if args.test:
                while True:
                    for color in ([254, 0, 0], [0, 254, 0], [0, 0, 254]):
                        for _ in range(20):
                            ser.write(packet(color))
                            time.sleep(0.05)

            import sounddevice as sd
            try:
                info = sd.query_devices(None if args.mic else args.device, "input")
            except ValueError:
                sys.exit(f"Audio input '{args.device}' not found. Try --mic or --list.")
            rate = int(info["default_samplerate"])
            channels = min(2, info["max_input_channels"])
            if args.style:
                analyzer, block = StyleAnalyzer(rate, args.style), StyleAnalyzer.HOP
                names = "  ".join(f"{i}={n}" for i, n in enumerate(STYLES, 1))
                print("Style:", args.style, "- type a number and Enter to switch:", names)
                follower = LyricsFollower(analyzer, args.song)
                follower.start()
                threading.Thread(target=read_keys, args=(analyzer, follower), daemon=True).start()
            elif args.smooth:
                analyzer, block = SmoothAnalyzer(rate), SmoothAnalyzer.HOP
            else:
                analyzer, block = Analyzer(rate), BLOCK
            print("Listening to", info["name"], "- press Ctrl+C to stop")
            with sd.InputStream(device=info["index"], channels=channels,
                                samplerate=rate, blocksize=block) as stream:
                while True:
                    data, _ = stream.read(block)
                    sound = data if args.style else data.mean(axis=1)
                    ser.write(packet(analyzer.process(sound)))
        except KeyboardInterrupt:
            ser.write(packet([0, 0, 0]))
            ser.flush()


if __name__ == "__main__":
    main()
