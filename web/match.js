// Finds the mood of a line. Does the same as line_moods in moods.py,
// and tests/test_web.py checks that both always agree.

const WORD_MOOD = new Map();
for (const [mood, { words }] of Object.entries(MOOD_DATA.moods)) {
  for (const word of words) WORD_MOOD.set(word, mood);
}
const SPECIAL = new Map(Object.entries(MOOD_DATA.special));
const OPPOSITE = new Map(Object.entries(MOOD_DATA.opposite));
const NOT = new Set(MOOD_DATA.not);
const NOT_ENDS = new RegExp(MOOD_DATA.notEnds, "u");
const WORDS = /[\p{L}\p{Nl}\p{No}]+(?:'[\p{L}\p{Nl}\p{No}]*)?/gu;

function wordMood(word) {
  word = SPECIAL.get(word) ?? word;
  const tries = [word];
  for (const ending of ["s", "es", "ed", "d", "in'", "in", "ing", "y"]) {
    if (word.endsWith(ending) && word.length - ending.length >= 3) {
      const base = word.slice(0, -ending.length);
      tries.push(base, base + "e");
      if (base.at(-1) === base.at(-2)) tries.push(base.slice(0, -1));   // running -> run
    }
  }
  const known = tries.find((t) => WORD_MOOD.has(t));
  return known ? WORD_MOOD.get(known) : null;
}

// Every word that has a mood: {word, mood, not}. "not" is the word that flipped it.
function findWords(text) {
  const found = [];
  for (const part of text.toLowerCase().replaceAll("\u2019", "'").split(NOT_ENDS)) {
    const words = part.match(WORDS) ?? [];
    words.forEach((word, i) => {
      const mood = wordMood(word);
      if (!mood) return;
      const before = words.slice(Math.max(0, i - MOOD_DATA.notReach), i);
      const not = OPPOSITE.has(mood) ? before.findLast((w) => NOT.has(w)) : undefined;
      found.push({ word, mood: not ? OPPOSITE.get(mood) : mood, not: not ?? null });
    });
  }
  return found;
}

// The mood with the most words. On a tie, the one that came first.
function lineMood(text) {
  const words = findWords(text);
  const counts = new Map();
  for (const { mood } of words) counts.set(mood, (counts.get(mood) ?? 0) + 1);
  let best = null;
  for (const [mood, count] of counts) {
    if (best === null || count > counts.get(best)) best = mood;
  }
  return { mood: best, counts, words };
}
