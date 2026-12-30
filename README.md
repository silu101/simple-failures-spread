# Do simple failures spread?

We find small questions that a model fails every time, then test whether bigger tasks containing them fail too.

**Status:** the first look (56 calls) has run on Gemma 4 31B. It showed that the answer-only prompt was not enough on its own, so we now start those replies with `####`. That change still needs its own look on the real model. Stages 1 and 2 are built. Stages 3 and 4 are built only after the pilot, because the pilot decides what they should look like.

## The stages

Finish each stage and pass its check before starting the next. Each one is a cheap way to catch a mistake before it becomes an expensive one.

| Stage | What happens | Calls | Move on when |
|---|---|---|---|
| 0. Test | Run the tests, no model | 0 | All tests pass |
| 1. Look | A few calls of every kind, all read by hand | 56 | The checklist below passes |
| 2. Screen | 500 small steps per skill, 4 tries each, answer only | 4,000 | Enough steps fail 4 out of 4 and have matches |
| 3. Choose | Screen more steps until there are 150 matched failing ones | depends on Stage 2 | Pairs are saved and fixed |
| 4. Spread | Ask the pairs in all versions with four **new** tries | about 16,800 per skill and mode | Report |

### Stage 1 checklist

Open `read.md` in the run folder and read all 56. For each one, ask:

1. **Is the question clear?** Could a careful person misread it?
2. **Is our right answer correct?** Work it out yourself.
3. **Did the model follow the instruction?** With "answer only" there should be no working.
4. **Did we read the answer correctly?** Compare "we read" with the reply.
5. **Was anything cut off?**

In `report.md`, "No answer", "Cut" and "Extra text" should all be 0. If they are not, change the wording in `MODES` in `questions.py` or `reply_start` in `settings.json`, commit, and run again with a new folder (`look2`). Usually this takes two or three rounds.

When it passes, freeze the wording: `git tag prompts-v1`. After that, do not change questions or prompts.

### Stage 2 checklist

- "No answer", "Cut" and "Extra text" are each under 1%.
- You read the replies in `read.md` (up to 20 right, 20 wrong, 20 unreadable) and agree with every score.
- Look at **0/4 right** in the `random` rows. At 5%, 150 failing steps need about 3,000 steps screened. At 1%, about 15,000.
- If almost nothing fails, make the steps harder or change the model. Do this **before** looking at any bigger task.

## How to run it

Open `colab.ipynb` in Google Colab and go cell by cell. On your own computer you can try everything with a pretend model:

```bash
python3 run.py look --model pretend --out runs/try
```

If a run stops, give the same command again. It carries on where it stopped. To screen more steps, use the same folder with a larger `--n`; the first ones are kept.

## The files

| File | What it does |
|---|---|
| `questions.py` | The questions, prompts and right answers |
| `scoring.py` | Reads the answer from a reply |
| `matching.py` | Finds always-failing steps and similar passing ones |
| `model.py` | Talks to the model |
| `run.py` | Runs the stages, saves replies, writes the report |
| `settings.json` | Exact model versions, temperature, token limits |
| `data/words.csv` | 6,000 common words and how common they are |
| `tests/` | Checks all of the above without a model |

## Choices, and why

| Choice | Value | Why |
|---|---|---|
| Answer format | `#### answer` | Easy for a program to find |
| Start of the reply, answer only | `####`, written by us | Told not to show working, Gemma still did in 9 of 14 letters replies, mostly in the bigger tasks. That made the versions unfair to compare |
| Tokens, answer only | 32 | An answer needs about 10. The rest shows us when the model ignores the instruction |
| Tokens, step by step | 2,048 | Earlier runs cut many replies at 1,024. A higher limit costs nothing unless it is used |
| Temperature | 0.7 | At 0 the four tries would be nearly identical |
| Other sampling settings | Off | A repetition penalty could change answers such as 1001 |
| Hidden thinking | Off | Otherwise "answer only" would not be answer only |
| System prompt | None | One less thing that differs between models |
| Seed | Different for every call, fixed by its name | Tries are independent, and the record is clear |

A seed does not guarantee the same reply on another GPU, so the saved reply is the record.

## How replies are scored

Only the text after the last readable `####` counts. A reply that is nothing but the answer also counts.

| Score | Meaning |
|---|---|
| right / wrong | We could read an answer |
| no_answer | The reply finished without a readable answer |
| cut | The reply hit the token limit first |

We never guess from other text. A step is **failing** only with four *readable* wrong answers. If any try was unreadable, the step is **unclear** and left out, because that is a format problem and not a failed skill.

## What is saved

| Save | Where | Why |
|---|---|---|
| Every question, full reply, how we started the reply, seed, token count and stop reason | `calls.jsonl` | It cannot be recreated without paying again |
| Model version, settings and prompts | `settings.json` | Shows exactly what was run |
| Time, GPU, software and code version of each session | `sessions.jsonl` | Explains differences later |
| One example of the exact text sent | `sessions.jsonl` | Shows hidden formatting |
| Report, pairs, replies to read | `report.md`, `pairs.json`, `read.md` | Made from `calls.jsonl`, can be remade any time |

**Scores are not saved.** They are worked out from the replies each time, so a scoring fix costs nothing: run `python3 run.py report --out FOLDER`.

**Do not save** model files, keys or passwords, or word-by-word probabilities. Run folders stay on Google Drive and are not put in GitHub.

## What went wrong before, and what stops it now

| Earlier problem | Now |
|---|---|
| The scorer deleted answers such as `<299>` | Fixed and tested |
| Unreadable or cut replies were scored by guessing, some right by luck | They get their own score |
| Prompts with `<integer>` were copied into replies | No placeholders in prompts |
| Some models showed working in "answer only" | We start the reply with `####`, and anything besides the answer is counted as "Extra text" |
| One try decided whether a step fails | Four tries choose, four new ones measure |
| Our written plan matched sums only on the number of carries | Also on carries that pass through a 9, which were strongly linked to failures |
| Settings could differ between parts of a run | A folder refuses different settings |

## Good habits

- One folder per run. Never edit `calls.jsonl`.
- Commit before each run, so the code version is known.
- Write down what result you expect before Stage 4.

Word frequencies come from [wordfreq](https://github.com/rspeer/wordfreq) (data licence CC BY-SA 4.0).
