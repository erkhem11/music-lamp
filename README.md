# music_light

`music_light.ino` runs on the Arduino (pins: red 10, green 11, blue 9).
`music_light.py` listens to the Mac's audio and sends light levels to it over USB.
`music_light_old_pins.txt` is the earlier sketch with the old pin numbers, kept for reference.

## Run

1. Upload `music_light.ino` from the Arduino IDE, then close the Serial Monitor (it blocks the port).
2. In Terminal:

```bash
~/.venvs/music_light/bin/python ~/Documents/Arduino/music_light/music_light.py
```

Useful options: `--mic` (microphone instead of BlackHole), `--style flow`, `--test`
(cycles red/green/blue, no audio), `--list` (shows audio devices and serial ports),
`--port /dev/cu.usbmodemXXXX` (pick the port yourself).

The Python environment lives outside this folder, at `~/.venvs/music_light`, so the
Arduino IDE doesn't scan it. To rebuild it:

```bash
/opt/anaconda3/bin/python3 -m venv ~/.venvs/music_light
~/.venvs/music_light/bin/pip install numpy sounddevice pyserial
```
