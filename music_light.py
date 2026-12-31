"""Listens to the laptop's audio and sends light levels to the Arduino.

python music_light.py --demo             try it here, with no lamp and no sound
python music_light.py                    listens to BlackHole
python music_light.py --mic              listens to the microphone
python music_light.py --style lyrics     colors follow the meaning of the words
    Finds the song by itself in the Spotify and Apple Music apps. For YouTube and
    others, add --song "Artist - Title" and then play the song from the start.
python music_light.py --style flow       the other styles are listed in styles.py;
                                         while it runs, type 1-6 + Enter to switch
python music_light.py --smooth           the normal mode with softer blending
python music_light.py --test             no audio, cycles red/green/blue
python music_light.py --list             shows audio devices and ports

The light stays at 3 flashes a second or less. Add --fast for the faster lights,
which can be dangerous for people with photosensitive epilepsy.
Add --preview to see the light in the Terminal instead of on the lamp.
Close the Arduino Serial Monitor first, or the port will be busy.
"""
import argparse
import sys
import threading
import time

from arduino import find_port, packet
from calm import Calm
from demo import RATE, Demo
from lyrics import LyricsFollower
from preview import Preview
from sound import BLOCK, Analyzer, SmoothAnalyzer
from styles import STYLES, StyleAnalyzer, switch_style

WARNING = ("Warning: the light can flash fast. This can be dangerous for people with "
           "photosensitive epilepsy.\nLeave out --fast to keep it at 3 flashes a second or less.")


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
            switch_style(analyzer, STYLES[int(choice) - 1])


def read_options():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true",
                    help="show made-up music in the Terminal, needs no lamp and no sound")
    ap.add_argument("--preview", action="store_true",
                    help="show the light in the Terminal instead of on the lamp")
    speed = ap.add_mutually_exclusive_group()
    speed.add_argument("--calm", action="store_true",
                       help="at most 3 flashes a second (this is already the normal way)")
    speed.add_argument("--fast", action="store_true",
                       help="faster lights, can be dangerous with photosensitive epilepsy")
    ap.add_argument("--port")
    ap.add_argument("--device", default="BlackHole", help="audio input name")
    ap.add_argument("--mic", action="store_true", help="listen to the microphone")
    ap.add_argument("--style", choices=STYLES)
    ap.add_argument("--song", help='"Artist - Title", for the lyrics style')
    ap.add_argument("--smooth", action="store_true",
                    help="the normal mode with softer blending")
    ap.add_argument("--test", action="store_true", help="cycle red, green and blue")
    ap.add_argument("--list", action="store_true", help="show audio devices and ports")
    args = ap.parse_args()
    if args.demo and (args.mic or args.song or args.smooth or args.test):
        ap.error("--demo makes its own sound, use it alone or with --style")
    if args.demo and args.fast:
        ap.error("--demo is always calm, because strangers will run it")
    if args.song:
        args.style = "lyrics"
    return args


def show_devices():
    import sounddevice as sd
    from serial.tools import list_ports
    print(sd.query_devices())
    for p in list_ports.comports():
        print(p.device, "-", p.description)


def open_light(args):
    """The Arduino, or the Terminal when there is no lamp."""
    if args.preview or args.demo:
        return Preview()
    import serial
    return serial.Serial(args.port or find_port(), 115200)


def cycle_colors(light, seconds):
    while True:
        for color in ([254, 0, 0], [0, 254, 0], [0, 0, 254]):
            for _ in range(seconds * 20):
                light.write(packet(color))
                time.sleep(0.05)


def open_sound(args):
    """Returns the sound to listen to, and the analyzer that turns it into light."""
    if args.demo:
        analyzer = StyleAnalyzer(RATE, args.style or "lyrics")
        return Demo(analyzer, args.style), analyzer, analyzer.HOP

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
    stream = sd.InputStream(device=info["index"], channels=channels,
                            samplerate=rate, blocksize=block)
    return stream, analyzer, block


def main():
    args = read_options()
    if args.list:
        show_devices()
        return

    if args.fast:
        print(WARNING)
    with open_light(args) as light:
        output = light if args.fast else Calm(light)
        if isinstance(light, Preview):
            print("Showing the light here. Press Ctrl+C to stop")
        else:
            print("Connected to", light.port)
            time.sleep(2)          # the Mega restarts when the port opens
        try:
            if args.test:
                cycle_colors(output, 1 if args.fast else 5)    # calm needs time to blend
            sound, analyzer, block = open_sound(args)
            if isinstance(light, Preview):
                light.analyzer = analyzer      # so it can show the style
            with sound:
                while True:
                    data, _ = sound.read(block)
                    if not isinstance(analyzer, StyleAnalyzer):
                        data = data.mean(axis=1)       # only the styles use stereo
                    output.write(packet(analyzer.process(data)))
        except KeyboardInterrupt:
            light.write(packet([0, 0, 0]))
            light.flush()


if __name__ == "__main__":
    main()
