# Plan

The lamp already works. Each stage keeps it working.

## 1. Clean up and tests

- Tests that record what the lights do now, using made-up sound and made-up lines.
- Split `music_light.py` into small files. The start command stays the same.

## 2. README with a wiring picture

- What the lamp does, with the lyrics mode first, because it is the special part.
- A wiring picture. It needs the real parts, nothing guessed. Still to do.
- How to set up the Mac sound (BlackHole), Python and the Arduino.
- Say that the lyrics mode sends the song title and artist to lrclib.net.
- `--demo` and `--preview`, so anyone can try it without the lamp.
- A web page with a drawn lamp, and a moving picture for the README.

## 3. Video and GitHub

- A short video of the lamp following the words. Check the music rights first.
- MIT license, and a look through all files and commits for private things.
- Tests and the web page run on GitHub.
- Try the cleaned-up version on the real lamp. Still to do.

## Run the tests

From this folder, with no lamp, microphone or internet needed:

```bash
~/.venvs/music_light/bin/python -m unittest
```
