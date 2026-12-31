# Music lamp

A lamp that moves with the music on my Mac. In **lyrics mode**, its color follows
the meaning of the words being sung: pink for love, blue for sad, yellow for happy.

> **Flashing light:** the lamp stays at 3 flashes a second or less. With `--fast` it can
> flash much faster, which can be dangerous for people with photosensitive epilepsy.
> This limit was tested with made-up sound. It is not a medical promise.

![A drawn lamp changes color with the mood of each made-up line](docs/demo.svg)

I'm Erkhembileg, and I built this with help from Claude.

## Try it in the browser

**[Open the live page](https://erkhem11.github.io/music-lamp/).** Write a line, and the
drawn lamp takes the color of its mood and shows which words decided it. What you write
is not sent or saved.

It also works without internet: download this folder and double-click `web/index.html`.

## Try it in the Terminal

The demo makes up its own beat and its own lines, plays no sound, and shows the
light in the Terminal. It only needs Python 3 and `numpy`. The other two packages
are for the real lamp.

```bash
python3 -m venv ~/.venvs/music_light
~/.venvs/music_light/bin/pip install numpy sounddevice pyserial
~/.venvs/music_light/bin/python music_light.py --demo
```

Press Ctrl+C to stop. Add `--style lyrics` to stay in lyrics mode.

## How a line becomes a color

1. The program finds the song playing in the Spotify or Apple Music app.
2. It gets the lyrics with the time of each line from [lrclib.net](https://lrclib.net).
3. It looks for words it knows. Each mood has a list of words and a color.
4. When the line is sung, the lamp blends to that color. The voice moves the brightness.

For example, "I kiss my darling teapot" has two love words, so it turns pink.
"This is not a very happy soup" turns blue, because "not" flips happy to sad.
A line with no known words keeps the last color. If there are no lyrics, the lamp
follows the singing voice instead.

This is simple word matching, not real understanding. It misses jokes and stories,
and it only knows English words. You can add your own words
in `moods.py`. Then update the page and the picture:

```bash
~/.venvs/music_light/bin/python -m tools.make_web_moods
~/.venvs/music_light/bin/python -m tools.make_demo_svg
```

## Run it with the lamp

1. Upload `music_light.ino` to an Arduino Mega 2560, then close the Serial Monitor.
2. Install [BlackHole](https://existential.audio/blackhole/) and send the Mac's sound
   to it, so the program can hear the music. Or use the microphone with `--mic`.
3. Start it:

```bash
~/.venvs/music_light/bin/python music_light.py --style lyrics
```

For YouTube and others, add `--song "Artist - Title"` and play the song from the start.

| Option | What it does |
| --- | --- |
| no option | bass is red, middle is green, high is blue |
| `--style flow` | also `pulse`, `spectrum`, `sunset`, `voice` and `lyrics` |
| `--smooth` | the first mode with softer blending |
| `--fast` | faster lights, see the warning at the top |
| `--preview` | shows the light in the Terminal instead of on the lamp |
| `--test` | shows red, green and blue in turn, to check the wires |
| `--list` | shows audio inputs and ports |

With `--style`, type 1 to 6 and Enter to switch while it runs.

## Privacy

Lyrics mode sends the song title and artist to lrclib.net to find the lyrics.
The other modes and the demo send nothing. The program does not save sound or lyrics.

## Wiring

- Arduino Mega 2560
- Red is pin 10, green is pin 11, blue is pin 9
- The lamp runs on 5 V from USB

A full wiring picture will follow. Please wait for it before you build one.

> **Do not copy this onto a lamp that uses mains power (the wall socket).** That can
> kill you. This is only for a 5 V lamp.

## Tests

This cleaned-up version has been tested with made-up sound.

The tests need no lamp, microphone or internet. Two of them also need Node, to check that
the page finds the same moods as the lamp. Without Node they are skipped.

```bash
~/.venvs/music_light/bin/python -m unittest
```

## License

My code is under the [MIT license](LICENSE). numpy, sounddevice, pyserial and BlackHole
are made by other people and have their own licenses.
