"""What we ask: the small steps, their seven versions, and the two ways of answering.

Nothing here talks to a model, so every question and right answer can be checked by eye.
"""
import csv
import random
from pathlib import Path

SKILLS = ["addition", "letters"]
VERSIONS = ["step", "story", "form", "plus1", "plus2", "later1", "later2"]
# step = the small step alone     story, form = same step, new wording
# plus1, plus2 = bigger tasks     later1, later2 = only the later steps, right value given
MODES = {
    "answer": "Do not show any working. Write only the final answer after ####.",
    "steps": "Show your working step by step. Then write the final answer on the last line after ####.",
}


# ---------------------------------------------------------------- the small steps
def carries(a, b):
    """(number of carries, how many of them pass through a column that adds to 9)."""
    count = through_nine = carry = 0
    while a or b:
        column = a % 10 + b % 10
        through_nine += column == 9 and carry
        carry = int(column + carry > 9)
        count += carry
        a, b = a // 10, b // 10
    return count, through_nine


def addition_items(n):
    """Half ordinary random sums, half where a carry passes through a 9 (these failed most in earlier runs).

    Only the random half says how often the model fails in general.
    """
    rng, seen, items = random.Random(1), set(), []
    while len(items) < n:
        group = ["random", "carry_through_9"][len(items) % 2]
        digits = rng.choice([2, 3, 3, 4, 4])
        a, b = (rng.randrange(10 ** (digits - 1), 10 ** digits) for _ in range(2))
        if a == b or (a, b) in seen or (group == "carry_through_9" and not carries(a, b)[1]):
            continue
        seen.add((a, b))
        items.append({"id": f"add-{a}-{b}", "skill": "addition", "group": group, "a": a, "b": b})
    return items


def letter_items(n):
    with open(Path(__file__).parent / "data" / "words.csv") as f:
        words = [(r["word"], float(r["frequency"])) for r in csv.DictReader(f)]
    rng, seen, items = random.Random(2), set(), []
    while len(items) < n:
        word, frequency = rng.choice(words)
        position = rng.randint(1, len(word))
        if (word, position) in seen:
            continue
        seen.add((word, position))
        items.append({"id": f"let-{word}-{position}", "skill": "letters", "group": "random",
                      "word": word, "position": position, "frequency": frequency})
    return items


def make_items(skill, n):
    """The first n items. A larger n keeps the earlier ones, so a run can be extended."""
    return addition_items(n) if skill == "addition" else letter_items(n)


# ---------------------------------------------------------------- right answers
def step_answer(item):
    return item["a"] + item["b"] if item["skill"] == "addition" else item["word"][item["position"] - 1]


def finish(skill, version, value):
    """Do the later steps on `value`. With a WRONG value, this gives the 'carried' answer."""
    if version in ("step", "story", "form"):
        return value
    two = version in ("plus2", "later2")
    if skill == "addition":
        return value * 2 - 50 if two else value * 2
    place = (ord(value) - ord("a") + 2) % 26
    return place + 1 if two else chr(ord("a") + place)


def right_answer(item, version):
    return finish(item["skill"], version, step_answer(item))


# ---------------------------------------------------------------- the wording
def nth(k):
    return f"{k}{'th' if 11 <= k % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(k % 10, 'th')}"


def question(item, version):
    if item["skill"] == "addition":
        a, b, total = item["a"], item["b"], step_answer(item)
        return {
            "step": f"What is {a} + {b}?",
            "story": f"A library has {a} books and buys {b} more. How many books does it have now?",
            "form": f"Paper: {a} sheets. Card: {b} sheets. Total sheets:",
            "plus1": f"Add {a} and {b}, then double the total. What number do you get?",
            "plus2": f"Add {a} and {b}, double the total, then subtract 50. What number do you get?",
            "later1": f"Double {total}. What number do you get?",
            "later2": f"Double {total}, then subtract 50. What number do you get?",
        }[version]
    word, k, letter = item["word"], nth(item["position"]), step_answer(item)
    move = "move 2 places forward in the alphabet (after z comes a)"
    place = "give the position of the new letter in the alphabet (a = 1)"
    return {
        "step": f'What is the {k} letter of "{word}"?',
        "story": f'Mia wrote the word "{word}" and circled its {k} letter. Which letter did she circle?',
        "form": f"Word: {word}. Position: {item['position']}. Letter:",
        "plus1": f'Take the {k} letter of "{word}", then {move}. Which letter do you get?',
        "plus2": f'Take the {k} letter of "{word}", {move}, then {place}. What number do you get?',
        "later1": f'Start with the letter "{letter}", then {move}. Which letter do you get?',
        "later2": f'Start with the letter "{letter}", {move}, then {place}. What number do you get?',
    }[version]


def prompt(item, version, mode):
    return question(item, version) + "\n\n" + MODES[mode]
