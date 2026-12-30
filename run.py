"""Ask a model questions, save every reply, and read the results.

  python run.py look   --model gemma-31b --out runs/look1      a few calls of every kind, to read by hand
  python run.py screen --model gemma-31b --out runs/pilot1     each small step 4 times, to find steady failures
  python run.py report --out runs/pilot1                       score again from the saved replies (no GPU)

If a run stops, give the same command again: it carries on where it stopped.
"""
import argparse
import json
import random
import subprocess
import time
import zlib
from collections import Counter, defaultdict
from pathlib import Path

from matching import groups, match
from model import load
from questions import MODES, SKILLS, VERSIONS, make_items, prompt, right_answer
from scoring import score

HERE = Path(__file__).parent
BATCH = 500


# ---------------------------------------------------------------- which calls to make
def make_calls(items, versions, modes, tries):
    calls = []
    for item in items:
        for version in versions:
            for mode in modes:
                for t in tries:
                    key = f"{item['id']}|{version}|{mode}|{t}"
                    calls.append({"key": key, "item": item, "version": version, "mode": mode, "try": t,
                                  "seed": zlib.crc32(key.encode()), "prompt": prompt(item, version, mode)})
    return calls


# ---------------------------------------------------------------- saving and reading
def read_calls(out):
    """Every saved reply, scored now. Scores are never stored, so a scoring fix needs no new GPU run."""
    path, rows = Path(out) / "calls.jsonl", []
    for line in path.read_text().splitlines() if path.exists() else []:
        r = json.loads(line)
        r["right"] = right_answer(r["item"], r["version"])
        r["reply"] = r.get("reply_start", "") + r["reply"]       # what we wrote for the model + what it wrote
        rows.append({**r, **score(r["reply"], r["finish_reason"], r["right"])})
    return rows


def repair(path):
    """If a crash left half a line at the end, drop it so that call is asked again."""
    data = path.read_bytes() if path.exists() else b""
    if data and not data.endswith(b"\n"):
        path.write_bytes(data[: data.rfind(b"\n") + 1])


def check_settings(out, model_name, settings):
    """One folder = one model and one set of settings and prompts. Stops you mixing two by accident."""
    now = {"model": model_name, "model_details": settings["models"].get(model_name),
           **{k: v for k, v in settings.items() if k != "models"}, "instructions": MODES,
           "questions_py": zlib.crc32((HERE / "questions.py").read_bytes())}
    path = Path(out) / "settings.json"
    if path.exists() and json.loads(path.read_text()) != now:
        raise SystemExit(f"{out} was made with a different model, settings or questions.py. Use a new --out folder.")
    path.write_text(json.dumps(now, indent=2))


def shell(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, cwd=HERE).stdout.strip()
    except OSError:
        return ""


def software():
    from importlib.metadata import PackageNotFoundError, version
    found = {}
    for name in ("vllm", "torch", "transformers"):
        try:
            found[name] = version(name)
        except PackageNotFoundError:
            found[name] = None
    return found


def ask(calls, model_name, out):
    settings = json.loads((HERE / "settings.json").read_text())
    if model_name != "pretend" and model_name not in settings["models"]:
        raise SystemExit(f"Unknown model. Choose from: {', '.join(settings['models'])}, pretend")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    check_settings(out, model_name, settings)
    path = out / "calls.jsonl"
    repair(path)
    done = {r["key"] for r in read_calls(out)}
    todo = [{**c, "reply_start": settings["reply_start"][c["mode"]]} for c in calls if c["key"] not in done]
    print(f"{len(calls)} calls, {len(calls) - len(todo)} already saved, {len(todo)} to ask")
    if not todo:
        return
    model = load(model_name, settings)
    start = time.time()
    with path.open("a") as f:
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            for c, (reply, reason, tokens) in zip(batch, model.ask(batch), strict=True):
                f.write(json.dumps({**c, "reply": reply, "finish_reason": reason, "tokens": tokens}) + "\n")
            f.flush()
            print(f"saved {i + len(batch)} of {len(todo)}, {(time.time() - start) / 60:.1f} min", flush=True)
    with (out / "sessions.jsonl").open("a") as f:
        f.write(json.dumps({
            "time": time.strftime("%Y-%m-%d %H:%M:%S"), "calls": len(todo),
            "minutes_asking": round((time.time() - start) / 60, 2),
            "code_version": shell("git", "rev-parse", "--short", "HEAD"),
            "uncommitted_changes": bool(shell("git", "status", "--porcelain")),
            "gpu": shell("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"),
            "software": software(), "exact_text_sent_example": model.wrap(todo[0])}) + "\n")


# ---------------------------------------------------------------- pages to read
def show(rows, title):
    text = [f"# {title}\n\nFor each one: is the right answer correct, and do you agree with the score?\n"]
    for r in rows:
        fence = "`" * 6
        text.append(f"## {r['key']}\n\n{fence}text\n{r['prompt']}\n{fence}\n\nReply ({r['tokens']} tokens, "
                    f"{r['finish_reason']}):\n\n{fence}text\n{r['reply']}\n{fence}\n\n"
                    f"Right answer **{r['right']}**, we read **{r['answer']}**, score **{r['status']}**\n")
    return "\n".join(text)


def percent(part, whole):
    return f"{part}/{whole} ({100 * part / whole:.1f}%)" if whole else "0/0"


def report(out):
    rows, out = read_calls(out), Path(out)
    if not rows:
        raise SystemExit(f"No replies in {out}")
    text = ["# Report\n", "## Can we trust the scores?\n",
            "| Skill | Version | Mode | Replies | Right | Wrong | No answer | Cut | Extra text | Longest |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    cells = defaultdict(list)
    for r in rows:
        cells[r["item"]["skill"], r["version"], r["mode"]].append(r)
    for (skill, version, mode), rs in cells.items():
        n, count = len(rs), Counter(r["status"] for r in rs)
        extra = percent(sum(r["extra_text"] for r in rs), n) if mode == "answer" else "-"
        text.append(f"| {skill} | {version} | {mode} | {n} | {percent(count['right'], n)} | "
                    f"{percent(count['wrong'], n)} | {percent(count['no_answer'], n)} | {percent(count['cut'], n)} | "
                    f"{extra} | {max(r['tokens'] for r in rs)} |")
    grouped = groups(rows)
    if grouped:
        text += ["\n## Which steps always fail?\n",
                 "Only the `random` rows say how often the model fails in general.\n",
                 "| Skill | Mode | Items | Steps | 0/4 right | Mixed | 4/4 right | Unclear |", "|---|---|---|---|---|---|---|---|"]
        for (skill, mode, group), names in sorted(count_groups(grouped).items()):
            n = sum(names.values())
            text.append(f"| {skill} | {mode} | {group} | {n} | {percent(names['failing'], n)} | {names['mixed']} | "
                        f"{names['passing']} | {names['unclear']} |")
        text += ["\n## Can we match them?\n", "| Skill | Mode | Failing | With a match | 1, 2, 3 matches |", "|---|---|---|---|---|"]
        pairs = match(grouped)
        for skill, mode in sorted({(g["item"]["skill"], g["mode"]) for g in grouped}):
            failing = [g for g in grouped if g["group"] == "failing" and (g["item"]["skill"], g["mode"]) == (skill, mode)]
            sizes = Counter(len(p["passing"]) for p in pairs if (p["skill"], p["mode"]) == (skill, mode))
            text.append(f"| {skill} | {mode} | {len(failing)} | {sum(sizes.values())} | {sizes[1]}, {sizes[2]}, {sizes[3]} |")
        (out / "pairs.json").write_text(json.dumps(pairs, indent=1))
    (out / "report.md").write_text("\n".join(text) + "\n")

    unreadable = [r for r in rows if r["status"] in ("no_answer", "cut")]
    rng = random.Random(0)
    if len(rows) <= 100:
        chosen = rows
    else:
        wrong = [r for r in rows if r["status"] == "wrong"]
        rest = [r for r in rows if r["status"] == "right"]
        chosen = [r for rs in (unreadable, wrong, rest) for r in rng.sample(rs, min(20, len(rs)))]
    (out / "read.md").write_text(show(chosen, f"Read these {len(chosen)} replies by hand"))
    print("\n".join(text))
    print(f"\nNow read {out}/read.md")


def count_groups(grouped):
    table = defaultdict(Counter)
    for g in grouped:
        table[g["item"]["skill"], g["mode"], g["item"]["group"]][g["group"]] += 1
    return table


# ---------------------------------------------------------------- commands
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["look", "screen", "report"])
    parser.add_argument("--model")
    parser.add_argument("--out", required=True)
    parser.add_argument("--n", type=int, help="small steps per skill (look: 2, screen: 500)")
    parser.add_argument("--skills", nargs="+", default=SKILLS, choices=SKILLS)
    parser.add_argument("--modes", nargs="+", choices=list(MODES), help="look: both, screen: answer")
    args = parser.parse_args()
    if args.command != "report":
        if not args.model:
            parser.error("--model is needed")
        look = args.command == "look"
        items = [i for skill in args.skills for i in make_items(skill, args.n or (2 if look else 500))]
        calls = make_calls(items, VERSIONS if look else ["step"], args.modes or (list(MODES) if look else ["answer"]),
                           [1] if look else [1, 2, 3, 4])
        ask(calls, args.model, args.out)
    report(args.out)


if __name__ == "__main__":
    main()
