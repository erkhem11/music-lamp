"""Draws docs/demo.svg: the lamp, the made-up lines from demo.py and their moods.

Run it after changing demo.py, moods.py or the lamp drawing in web/index.html:
    ~/.venvs/music_light/bin/python -m tools.make_demo_svg
"""
import colorsys
import re
from html import escape
from pathlib import Path

from demo import LINES
from moods import MOODS, plan_moods

HERE = Path(__file__).parent.parent
FILE = HERE / "docs" / "demo.svg"
LINE_TIME = 4                      # seconds for each line
BLEND_TIME = 1.2                   # seconds to blend to the next color
FADE_TIME = 0.5                    # seconds for the words to come or go
START = 1                          # begin here, when the first words are fully visible
TOTAL = LINE_TIME * len(LINES)


def css_color(hue):
    return "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hsv_to_rgb(hue % 1, 1, 1))


def at(seconds):
    return f"{100 * seconds / TOTAL:.2f}%"


def color_steps(hues):
    """Blends at the end of every line, the shortest way around like the lamp does."""
    steps = []
    for i, hue in enumerate(hues):
        end = (i + 1) * LINE_TIME
        turn = (hues[(i + 1) % len(hues)] - hue + 0.5) % 1 - 0.5
        steps.append(f"{at(i * LINE_TIME)}{{color:{css_color(hue)}}}")
        for part in range(7):
            time = end - BLEND_TIME * (1 - part / 6)
            steps.append(f"{at(time)}{{color:{css_color(hue + turn * part / 6)}}}")
    return "".join(steps)


def demo_svg():
    lamp = re.search(r"<!-- lamp:.*?-->(.*)<!-- /lamp -->",
                     (HERE / "web" / "index.html").read_text(), re.S)[1]
    lamp = re.sub(r"\n\s*", "\n", lamp).strip()
    moods = [mood for _, mood in plan_moods(list(enumerate(LINES)))[0]]
    words = "\n".join(
        f'<g class="line" style="animation-delay:{(i * LINE_TIME - START) - (TOTAL if i else 0)}s">'
        f'<text x="400" y="426">{escape(line)}</text>'
        f'<text x="400" y="472" class="mood">{mood}</text></g>'
        for i, (line, mood) in enumerate(zip(LINES, moods)))
    # Without animation only the first line is visible, so a still picture works too
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500" role="img" aria-labelledby="title">
<title id="title">A lamp changes color with the mood of each line, for example blue for sad</title>
<style>
svg{{--lamp-body:#cdbda8;--lamp-dark:#6d5a4a;--glow:0.7;color:{css_color(MOODS[moods[0]][0])};animation:color {TOTAL}s linear -{START}s infinite}}
text{{fill:#f8ebda;font:28px ui-rounded,"SF Pro Rounded",system-ui,sans-serif;text-anchor:middle}}
.mood{{font-size:36px;font-weight:700}}
.line{{opacity:0;animation:line {TOTAL}s linear infinite}}
.line:first-of-type{{opacity:1}}
@keyframes color{{{color_steps([MOODS[mood][0] for mood in moods])}}}
@keyframes line{{0%{{opacity:0}}{at(FADE_TIME)}{{opacity:1}}{at(LINE_TIME - FADE_TIME)}{{opacity:1}}{at(LINE_TIME)}{{opacity:0}}100%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{svg,.line{{animation:none}}}}
</style>
<clipPath id="wall"><rect width="800" height="370"/></clipPath>
<rect width="800" height="500" fill="#231a16"/>
<rect width="800" height="370" fill="#2b2120"/>
<g clip-path="url(#wall)"><g transform="translate(168 22) scale(1.16)">
{lamp}
</g></g>
<rect y="370" width="800" height="8" fill="#573624"/>
<g id="words">
{words}
</g>
</svg>
"""


if __name__ == "__main__":
    FILE.write_text(demo_svg())
    print("Saved", FILE)
