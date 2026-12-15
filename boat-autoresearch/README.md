# Research loop: answer five questions with cited passages

The smallest workbook. Demonstrates the loop without simulation. This is a harness for an autoresearch loop that does its research via the Flux API. It runs in a boat.dev sandbox.

The loop makes edits to a single file (`notes.md`) and scores them. It keeps an edit only if the score increases. The score is the percentage of questions in `questions.jsonl` that are answered in `notes.md` with a cited source. On each round of the loop:

1. The loop picks the first question that is unanswered
2. The loop calls Flux Search to find sources for that question
3. The loop calls Flux Fetch on the next source. If the page is a stub or block page, the loop rejects the source
4. The loop calls Flux Lineage to get the passages on the page that answer the question, with their character offsets
5. The loop adds the passages and source to `notes.md`, runs `eval.py` and keeps the edit if the score increased. If the score did not increase, the loop reverts the edit and tries the next source.

## Files

| File | Runs on | What it does |
| --- | --- | --- |
| `run.py` | your machine | Creates the sandbox, runs the loop, downloads `results/`, deletes the sandbox |
| `harness/loop.py` | sandbox | The loop and its research step. Uses the Python standard library only |
| `harness/eval.py` | sandbox | Prints `SCORE: x.xxxx`. The loop never edits it |
| `harness/notes.md` | sandbox | The one file the loop edits |
| `harness/questions.jsonl` | sandbox | The questions and the answers that count as correct |

## Results

The loop answered all 5 questions in 8 rounds (5 kept, 3 rejected). These numbers are from a single run on boat.dev, using a small sandbox: 99 seconds wallclock, 49 seconds billed, $0.00049 (`results/run.json`).

| Round | Question | Source tried | Score after | Decision |
| --- | --- | --- | --- | --- |
| 1 | q1 | nssdc.gsfc.nasa.gov | 0.2 | kept |
| 2 | q2 | nationalgeographic.com | 0.4 | kept |
| 3 | q3 | legacy.python.org | 0.4 | rejected: the page had 45 words |
| 4 | q3 | en.wikipedia.org | 0.6 | kept |
| 5 | q4 | forecast.weather.gov | 0.6 | rejected: the page had 78 words |
| 6 | q4 | nist.gov | 0.6 | rejected: the passages did not contain the answer |
| 7 | q4 | sciencenotes.org | 0.8 | kept |
| 8 | q5 | en.wikipedia.org | 1.0 | kept |

- `results/notes.md`: passages that the loop kept. Each passage has its URL, character offsets and Flux request ID.
- `results/results.jsonl`: one line per round, including the score, the decision and how long each Flux call took.

## Run it

You will need [uv](https://docs.astral.sh/uv/), a boat.dev API key and a Flux API key.

```bash
export BOAT_API_KEY=...
export FLUX_API_KEY=...
uv run run.py              # 8 rounds, then delete the sandbox
uv run run.py -n 12        # 12 rounds
uv run run.py --keep       # stop the sandbox and keep its snapshot instead of deleting it
```

To run the harness locally, you will need Python 3.9 or later.

```bash
cd harness
FLUX_API_KEY=... python3 loop.py 8
```

## Use it for your own experiment

Make these changes:

- `harness/questions.jsonl` or whatever your eval script reads.
- `harness/eval.py` so that it prints `SCORE:` for your metric and `MISS <id>` for each item that failed.
- `research()` in `harness/loop.py` so that it makes the edit your experiment needs.

## Keys

`run.py` reads `BOAT_API_KEY` and `FLUX_API_KEY` from environment variables. It passes `FLUX_API_KEY` into the sandbox as an environment variable, so that the loop can call Flux. The key is not written to a file. The sandbox is deleted at the end of the run, unless you pass `--keep`. The sandbox is created with `ttl_seconds=3600`, so if `run.py` exits without deleting the sandbox, boat.dev will stop the sandbox after 1 hour.
