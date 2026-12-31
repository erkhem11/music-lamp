# Plan

The lamp already works. Each stage keeps it working.

## 1. Clean up and tests

- Tests that record what the lights do now, using made-up sound and made-up lines.
- Split `music_light.py` into small files. The start command stays the same.

## 2. README with a wiring picture

- What the lamp does, with the lyrics mode first, because it is the special part.
- A wiring picture. It needs the real parts from Erhemee, nothing guessed.
- How to set up the Mac sound (BlackHole), Python and the Arduino.
- Say that the lyrics mode sends the song title and artist to lrclib.net.
- Fix what is out of date: the start command points to the old folder, and two
  sketches are mentioned but missing (`music_light_smooth.ino`, `music_light_old_pins.txt`).

## 3. Video and GitHub

- A short video of the lamp following the words. Check the music rights first.
- Choose a license and look through all files and commits for private things.
- Erhemee creates the GitHub repo and decides when it goes public.

## Run the tests

From this folder, with no lamp, microphone or internet needed:

```bash
~/.venvs/music_light/bin/python -m unittest
```
