"""Writes web/moods.js from moods.py, so the page knows the same words and colors.

Run it after changing moods.py:
    ~/.venvs/music_light/bin/python -m tools.make_web_moods
"""
import json
from pathlib import Path

import moods

FILE = Path(__file__).parent.parent / "web" / "moods.js"

# In Python \b knows every alphabet, in JavaScript only a to z. This means the same.
LETTER = r"[\p{L}\p{N}_]"
WORD_EDGE = f"(?:(?<={LETTER})(?!{LETTER})|(?<!{LETTER})(?={LETTER}))"


def moods_js():
    data = {
        "moods": {name: {"hue": hue, "words": words.split()}
                  for name, (hue, words) in moods.MOODS.items()},
        "not": sorted(moods.NOT),
        "notReach": moods.NOT_REACH,
        "notEnds": moods.NOT_ENDS.replace(r"\b", WORD_EDGE),
        "opposite": moods.OPPOSITE,
        "special": moods.SPECIAL,
    }
    return ("// Made from moods.py by tools/make_web_moods.py. Change moods.py, not this file.\n"
            f"const MOOD_DATA = {json.dumps(data, indent=1)};\n")


if __name__ == "__main__":
    FILE.write_text(moods_js())
    print("Saved", FILE)
