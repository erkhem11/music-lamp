"""The web page and the picture. All lines here are made up."""
import json
import re
import shutil
import subprocess
import unittest
import xml.etree.ElementTree as ET

from demo import LINES
from moods import MOODS, SPECIAL, line_moods, plan_moods
from tools import make_demo_svg, make_web_moods

WEB = make_web_moods.FILE.parent
NODE = shutil.which("node")

TEST_LINES = LINES + """
I kiss my darling teapot
The soup is cold and I cry
Good morning, golden toast
This is not a very happy sandwich
My socks dance all weekend
The kettle sleeps under the moon
A red button makes me scream
Green grass in the teapot garden
The spoon is on the table
not a very very happy spoon
not today, happy spoon
not big but happy
Oh no! Happy spoon
no; happy: spoon
not a button, not happy
a butter knife is not happy
nothing but love and butter
BUT HAPPY
the spoon is not sad
the spoon was never lonely
teapots never dance
don't smile at the soup
don\u2019t smile at the soup
DON\u2019T SMILE AT THE SOUP
I can't love this soup
soup without love
soup without a kiss
stop crying, little spoon
stop loving my sandwich
kissing and hugging the kettle
we were dancin' in the kitchen
we were dancin\u2019 in the kitchen
running, hopping, hoping
the leaves fell on the toast
the bread died and the jam flew
burnt toast, burning toast, burned toast
he lied, she is lying
sunny sunny sunny rain rain
rain kiss
kiss rain
love rain love rain
fire and ice and fire and stars
starry kettles and sleepy spoons
a dream of a wild orange
heartbroken teaspoon
the heart of the artichoke
sorry about the broken plate
free as a flying pancake
breathing under the blanket
ocean of porridge, sea of milk
no
not
without
constructor toString hasOwnProperty valueOf
prototype love __proto__ love
love_love happy2happy 3love
caf\u00e9 na\u00efve \u00fcber love
\u00e9but happy but\u00e9 happy
not \u00e9but happy
not \u4f60but happy
not but2 happy
\u0130stanbul smile \u00df kiss
\u043c\u043e\u0439 \u0447\u0430\u0439\u043d\u0438\u043a love
\u00bdlove \u00b2love love\u00bd
love\u2014not happy\u2014love
love \u2013 not \u2013 happy
'love' "happy" (sad) [rain]
rock'n'roll and rock 'n' roll
teapot's love, love's teapot
\U0001f496 love \U0001f496 happy \U0001f327 rain
s es ed ing y d
bass basses grasses kisses misses
ss ing sing sting king
  spaces   around   happy
tabs\thappy\tnot\tlove
...!?,,;;
12345 67890
""".strip("\n").split("\n") + [""]


def in_javascript(lines):
    """What the page finds: the counted moods in order, and the winner."""
    code = "\n".join((WEB / name).read_text() for name in ("moods.js", "match.js"))
    code += """
    const lines = JSON.parse(require("fs").readFileSync(0, "utf8"));
    console.log(JSON.stringify(lines.map((line) => {
      const { mood, counts } = lineMood(line);
      return [[...counts], mood];
    })));"""
    done = subprocess.run([NODE, "-e", code], input=json.dumps(lines), text=True,
                          capture_output=True, check=True, timeout=60)
    return json.loads(done.stdout)


@unittest.skipUnless(NODE, "Node is not on this computer")
class SameMoodAsPython(unittest.TestCase):
    def compare(self, lines):
        for line, (counts, mood) in zip(lines, in_javascript(lines), strict=True):
            with self.subTest(line):
                self.assertEqual(counts, [list(item) for item in line_moods(line).items()])
                self.assertEqual(mood, plan_moods([(0, line)])[1])

    def test_made_up_lines(self):
        self.assertGreaterEqual(len(set(TEST_LINES)), 60)
        self.compare(TEST_LINES)

    def test_every_word_with_every_ending(self):
        words = {word for _, words in MOODS.values() for word in words.split()} | set(SPECIAL)
        self.compare([f"{start}{word}{end}" for word in sorted(words) for start in ("", "not a ")
                      for end in ("", "s", "es", "ed", "d", "in'", "in", "ing", "y")])


class MadeFiles(unittest.TestCase):
    def test_web_moods_match_moods_py(self):
        self.assertEqual(make_web_moods.FILE.read_text(), make_web_moods.moods_js(),
                         "run: python -m tools.make_web_moods")

    def test_picture_matches_the_demo(self):
        self.assertEqual(make_demo_svg.FILE.read_text(), make_demo_svg.demo_svg(),
                         "run: python -m tools.make_demo_svg")


class Picture(unittest.TestCase):
    def test_is_small_and_has_every_line_and_mood(self):
        text = make_demo_svg.FILE.read_text()
        self.assertLess(len(text.encode()), 200_000)
        shown = [e.text for e in ET.fromstring(text).iter("{http://www.w3.org/2000/svg}text")]
        moods = [mood for _, mood in plan_moods(list(enumerate(LINES)))[0]]
        self.assertEqual(shown, [text for pair in zip(LINES, moods) for text in pair])


class StaysHere(unittest.TestCase):
    def test_no_links_to_other_places_and_nothing_sent_or_saved(self):
        for file in (*WEB.iterdir(), make_demo_svg.FILE):
            text = file.read_text().replace('xmlns="http://www.w3.org/2000/svg"', "")
            for word in ("http:", "https:", "//cdn", "@import", "fetch(", "XMLHttpRequest",
                         "WebSocket", "sendBeacon", "localStorage", "sessionStorage",
                         "indexedDB", "document.cookie"):
                with self.subTest(file=file.name, word=word):
                    self.assertNotIn(word, text)

    def test_page_only_loads_its_own_files(self):
        page = (WEB / "index.html").read_text()
        self.assertIn("default-src 'none'", page)
        self.assertEqual(re.findall(r'(?:src|href)="([^"]*)"', page),
                         ["data:,", "moods.js", "match.js"])


if __name__ == "__main__":
    unittest.main()
