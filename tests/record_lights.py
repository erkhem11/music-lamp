"""Saves what the lights do now, without the calm limit, into expected_lights.json.

Run it only when you change the lights on purpose:
    ~/.venvs/music_light/bin/python -m tests.record_lights
"""
import json
from pathlib import Path

from tests.fakes import made_up_song, run_program

FILE = Path(__file__).with_name("expected_lights.json")

# name: (options, extra settings)
CASES = {
    "normal": ([], {}),
    "mic": (["--mic"], {"sound": made_up_song()[:, :1]}),
    "smooth": (["--smooth"], {}),
    "flow": (["--style", "flow"], {}),
    "pulse": (["--style", "pulse"], {}),
    "spectrum": (["--style", "spectrum"], {}),
    "sunset": (["--style", "sunset"], {}),
    "voice": (["--style", "voice"], {}),
    "lyrics without a mood": (["--style", "lyrics"], {}),
    "lyrics with a mood": (["--style", "lyrics"], {"mood_hue": 0.93}),
}


def lights(name):
    options, settings = CASES[name]
    return run_program("--fast", *options, **settings).hex()


if __name__ == "__main__":
    FILE.write_text(json.dumps({name: lights(name) for name in CASES}, indent=1) + "\n")
    print("Saved", FILE)
