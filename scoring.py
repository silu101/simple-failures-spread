"""How a reply is scored. Rule: read only what follows ####. If that is unclear, never guess.
The one exception: a reply that is nothing but the answer, such as '1096', counts without ####.

Every reply gets one status:
  right       the answer after #### is correct
  wrong       the answer after #### is readable but not correct
  no_answer   the reply finished, but has no readable answer after ####
  cut         the reply hit the token limit before giving a readable answer
"""
import re


def clean(text):
    """Remove decoration only: **1,096**, <1096>, $1096$ and \\boxed{1096} all become 1096."""
    text = re.sub(r"\\(boxed|text|mathbf|textbf|mathrm)", " ", text).replace("{,}", "").replace("−", "-")
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    return re.sub(r"[*$`<>{}\[\]()\\\"'“”‘’]", " ", text).split("=")[-1].strip()


def read_answer(text, kind):
    """`kind` is int (a number) or str (a letter). None unless there is exactly one candidate."""
    if re.match(r"\W*(step\b|(\d+|[A-Za-z])[.):]\s+\S)", text, re.I):
        return None                                         # a heading such as '#### Step 2' or '#### 1. Add'
    text = clean(text)
    if kind is int:
        found = re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w%])", text)
        digits_elsewhere = len(re.findall(r"\d+(?:\.\d+)?", text)) != len(found)
        if len(found) != 1 or digits_elsewhere:
            return None
        value = float(found[0])
        return int(value) if value.is_integer() else value
    found = re.findall(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z])", text)
    return found[0].lower() if len(found) == 1 else None


def score(reply, finish_reason, right):
    """{'answer', 'status', 'extra_text'}. The last readable #### counts."""
    lines = [line for line in reply.strip().splitlines() if line.strip()]
    cut_line = len(lines) - 1 if finish_reason == "length" and not reply.endswith("\n") else None
    answer = None
    for i, line in enumerate(lines):
        if "####" not in line:
            continue
        after = line.split("####")[-1].strip()
        if not after and i + 1 < len(lines):                # '####' alone, answer on the next line
            i, after = i + 1, lines[i + 1]
        if i == cut_line:
            continue                                        # cut mid-answer: '#### 10' may be the start of 1096
        found = read_answer(after, type(right))
        answer = answer if found is None else found
    only = clean(reply.replace("####", " "))
    bare = finish_reason != "length" and re.fullmatch(r"-?\d+" if type(right) is int else r"[A-Za-z]", only)
    if answer is None and bare:
        answer = read_answer(only, type(right))
    if answer is None:
        status = "cut" if finish_reason == "length" else "no_answer"
    else:
        status = "right" if answer == right else "wrong"
    extra = bool(lines) and (not bare or "=" in reply)      # anything besides the answer, before or after ####
    return {"answer": answer, "status": status, "extra_text": extra}
