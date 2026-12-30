"""Sort steps by four tries, then match each always-failing step with similar always-passing ones."""
from collections import defaultdict

from questions import carries, step_answer


def groups(rows):
    """One entry per step and mode that has all four tries.

    failing   four readable wrong answers
    passing   four right answers
    unclear   a try had no readable answer: a format problem, not proof that the skill failed
    mixed     everything else
    """
    tries = defaultdict(dict)
    for r in rows:
        if r["version"] == "step" and r["try"] <= 4:
            tries[r["item"]["id"], r["mode"]][r["try"]] = r
    result = []
    for (_, mode), four in tries.items():
        if len(four) < 4:
            continue
        status = [four[t]["status"] for t in (1, 2, 3, 4)]
        if set(status) & {"no_answer", "cut"}:
            group = "unclear"
        else:
            group = {4: "passing", 0: "failing"}.get(status.count("right"), "mixed")
        result.append({"item": four[1]["item"], "mode": mode, "group": group,
                       "answers": [four[t]["answer"] for t in (1, 2, 3, 4)]})
    return result


def must_be_same(item):
    if item["skill"] == "letters":
        return len(item["word"]), item["position"]
    a, b = item["a"], item["b"]
    return len(str(a)), len(str(b)), len(str(a + b)), a > b, *carries(a, b)


def distance(x, y):
    if x["skill"] == "letters":
        return abs(x["frequency"] - y["frequency"])
    return abs(step_answer(x) - step_answer(y))


def match(grouped, most=3):
    """Up to `most` passing steps each. A passing step is used once. Everyone gets a first match before
    anyone gets a second."""
    free, pairs = defaultdict(list), []
    for g in grouped:
        key = (g["item"]["skill"], g["mode"], must_be_same(g["item"]))
        if g["group"] == "passing":
            free[key].append(g["item"])
        elif g["group"] == "failing":
            pairs.append((key, {"skill": g["item"]["skill"], "mode": g["mode"], "failing": g["item"],
                                "failing_answers": g["answers"], "passing": []}))
    for _ in range(most):
        for key, pair in pairs:
            if free[key]:
                best = min(free[key], key=lambda item: distance(pair["failing"], item))
                free[key].remove(best)
                pair["passing"].append(best)
    return [pair for _, pair in pairs if pair["passing"]]
