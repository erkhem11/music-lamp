"""Listens to the laptop's audio and sends light levels to the Arduino.

Install:  python3 -m pip install numpy sounddevice pyserial
Run:      python3 music_light.py            (listens to BlackHole)
          python3 music_light.py --mic      (listens to the microphone)
          python3 music_light.py --style flow   (best looking, see styles.py;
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
import sys
import threading
import time

from arduino import find_port, packet
from lyrics import LyricsFollower
from sound import BLOCK, Analyzer, SmoothAnalyzer
from styles import STYLES, StyleAnalyzer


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
