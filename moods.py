"""Finds the mood of the words in a song, and the color for each mood."""
import re

# Each mood has a color (0 red, 0.17 yellow, 0.33 green, 0.5 cyan, 0.67 blue,
# 0.83 purple-pink) and the words that point to it. Add your own words here.
MOODS = {
    "love": (0.93, "love lover heart kiss baby darling honey babe hold touch lips "
                   "arms beautiful forever marry adore romance sweet valentine mine"),
    "sad": (0.63, "sad cry tear lonely alone goodbye miss lost lose hurt pain broken "
                  "break sorry gone leave left regret empty cold rain blue grey gray "
                  "fall fade die death grave ache sorrow heartbreak heartbroken without"),
    "happy": (0.14, "happy smile laugh joy sun sunshine sunlight sunny shine summer gold "
                    "golden yellow good great wonderful fun bright morning celebrate"),
    "party": (0.83, "dance party club drink music beat dj floor tonight wild crazy jump "
                    "bass rock groove shake move purple neon weekend"),
    "angry": (0.0, "hate angry anger rage fight war blood kill enemy liar lie devil hell "
                   "scream burn gun bullet revenge evil monster red"),
    "fire": (0.055, "fire flame hot heat ember desert orange spark blaze"),
    "night": (0.72, "night dark darkness moon moonlight star midnight dream sleep shadow "
                    "ghost space galaxy silence"),
    "nature": (0.36, "green tree grass forest garden leaf grow earth field mountain "
                     "home peace spring river"),
    "hope": (0.50, "hope sky heaven angel fly wing free freedom ocean sea wave water "
                   "breathe believe light rise faith pray alive wind"),
}
NOT = {"not", "no", "never", "don't", "dont", "can't", "cant", "won't", "wont",
       "didn't", "ain't", "isn't", "without", "stop"}
NOT_REACH = 3                      # "not" changes the next 3 words...
NOT_ENDS = r"[,.;:!?\u2013\u2014]|\bbut\b"   # ...but never goes past one of these
OPPOSITE = {"love": "sad", "happy": "sad", "hope": "sad", "sad": "hope"}
SPECIAL = {"cried": "cry", "cries": "cry", "died": "die", "dying": "die", "lying": "lie",
           "dies": "die", "leaves": "leave", "leaving": "leave", "broke": "break",
           "flew": "fly", "flies": "fly", "hearts": "heart", "loving": "love",
           "smiling": "smile", "dancing": "dance", "burnt": "burn", "fell": "fall"}
WORD_MOOD = {word: mood for mood, (_, words) in MOODS.items() for word in words.split()}


def mood_name(hue):
    return next((mood for mood, (color, _) in MOODS.items() if color == hue), None)


def word_mood(word):
    word = SPECIAL.get(word, word)
    tries = [word]
    for ending in ("s", "es", "ed", "d", "in'", "in", "ing", "y"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            base = word[:-len(ending)]
            tries += [base, base + "e"]
            if base[-1] == base[-2]:
                tries.append(base[:-1])        # running -> run
    return next((WORD_MOOD[t] for t in tries if t in WORD_MOOD), None)


def line_moods(text):
    """Counts the moods in one line, so {"love": 2, "night": 1}."""
    found = {}
    for part in re.split(NOT_ENDS, text.lower().replace("\u2019", "'")):
        words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]*)?", part)
        for i, word in enumerate(words):
            mood = word_mood(word)
            if mood:
                if NOT & set(words[max(0, i - NOT_REACH):i]):
                    mood = OPPOSITE.get(mood, mood)
                found[mood] = found.get(mood, 0) + 1
    return found


def plan_moods(lines):
    """Gives every line a mood. Lines without clear words keep the last one."""
    totals = {}
    counts = [line_moods(words) for _, words in lines]
    for found in counts:
        for mood, n in found.items():
            totals[mood] = totals.get(mood, 0) + n
    if not totals:
        return [], None
    main = max(totals, key=totals.get)
    plan, mood, unclear = [], main, 0
    for (start, _), found in zip(lines, counts):
        if found:
            # On a tie, the mood that fits the whole song better wins
            mood = max(found, key=lambda m: (found[m], totals[m]))
            unclear = 0
        else:
            unclear += 1
            if unclear >= 3:
                mood = main                    # drift back to the song's own color
        plan.append((start, mood))
    return plan, main
