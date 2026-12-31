"""Finds the song that is playing and its timed lyrics, and follows along."""
import json
import re
import subprocess
import threading
import time

from moods import MOODS, plan_moods


def read_lrc(text):
    """Turns "[01:23.45] words" lines into a sorted list of (seconds, words)."""
    lines = []
    for row in text.splitlines():
        stamps = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", row)
        words = re.sub(r"\[[^\]]*\]", "", row).strip()
        lines += [(int(m) * 60 + float(sec), words) for m, sec in stamps]
    return sorted(lines)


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
