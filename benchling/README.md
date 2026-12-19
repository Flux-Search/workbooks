# Benchling: a notebook entry where every parameter cites its source

This workbook drafts a [Benchling](https://www.benchling.com) notebook entry for a PCR with Q5 High-Fidelity DNA Polymerase. Each protocol parameter in the entry quotes the passage from the manufacturer's documentation that supports it. The Sources table lists the page, character span and Flux request ID for each passage. The research is done with the Flux API and the loop runs in a boat.dev sandbox.

## Question

Can the loop ground all five parameters with a cited passage, using only what Flux finds?

| Id | Parameter | Value that counts as correct |
| --- | --- | --- |
| p1 | Initial denaturation | 98°C |
| p2 | Extension time | 20–30 seconds per kb |
| p3 | Primer concentration | 0.5 µM |
| p4 | dNTP concentration | 200 µM |
| p5 | Annealing temperature | 3°C above the primer Tm |

## How it works

The loop edits one file, `harness/entry.json`, which is the request body for Benchling's [`POST /api/v3/entry`](https://docs.benchling.com/docs/api/benchling-api/entry/create). An edit is only kept if it increases the score. The score is the fraction of parameters that have a list item containing an expected value and a row in the entry's Sources table. On each round:

1. The loop picks the first parameter that isn't grounded yet.
2. The loop calls Flux Search to find sources for its question.
3. The loop calls Flux Fetch on the next source and rejects a page with fewer than 150 words. If Fetch fails with a server error, the loop lets Lineage decide instead (see below).
4. The loop calls Flux Lineage to get the three passages on the page that best answer the question, with their character offsets.
5. The loop adds the passages as a list item and the source as a table row, runs `eval.py` and keeps the edit if the score increased. Otherwise it reverts the edit and tries the next source.

`eval.py` also checks the rules Benchling applies to a new entry: it must have a name and a folder, a section as the first part, and one cell per column in every table row. An entry that breaks one of these rules scores 0.

After the rounds, `benchling.py` sends the entry to Benchling, or writes the request it would send (a dry run).

## Files

| File | Runs on | What it does |
| --- | --- | --- |
| `run.py` | your machine | Creates the sandbox, runs the loop, downloads `results/`, deletes the sandbox |
| `harness/loop.py` | sandbox | The loop and its research step |
| `harness/eval.py` | sandbox | Prints `SCORE: x.xxxx`. The loop never edits it |
| `harness/entry.json` | sandbox | The one file the loop edits: the Benchling entry |
| `harness/protocol.jsonl` | sandbox | The parameters, their questions and the values that count as correct |
| `harness/benchling.py` | sandbox | Creates the entry in Benchling, or records the request in a dry run |

The harness uses the Python standard library only.

## Results

All five parameters were grounded in 8 rounds (5 kept, 3 rejected). These numbers are from a single run on boat.dev using a small sandbox: 83 seconds from start to finish, 41 seconds billed, $0.00041 (`results/run.json`). Benchling credentials were not set, so this was a dry run: `results/benchling.json` contains the request that would have been sent to Benchling, but nothing was sent.

| Round | Parameter | Source tried | Score after | Decision |
| --- | --- | --- | --- | --- |
| 1 | p1 | neb.com video page (tips for Q5) | 0.0 | rejected: the passages did not contain the value |
| 2 | p1 | neb.com, routine PCR protocol (E0555) | 0.2 | kept |
| 3 | p2 | neb.com, Q5 kit manual (E0555) | 0.4 | kept |
| 4 | p3 | neb.com FAQ on primer concentration | 0.4 | rejected: the passages did not contain the value |
| 5 | p3 | neb.com, PCR optimization (E0555) | 0.6 | kept |
| 6 | p4 | neb.com, PCR optimization (E0555) | 0.8 | kept |
| 7 | p5 | neb.com video page (primer Tm) | 0.8 | rejected: the passages did not contain the value |
| 8 | p5 | neb.com, PCR optimization (E0555) | 1.0 | kept |

The passage kept for p5, as it appears in the entry:

> 10–30 second annealing step at 3°C above the Tm of the lower Tm primer.

- `results/entry.json`: the finished entry, ready for `POST /api/v3/entry` once `folderId` is set.
- `results/results.jsonl`: one line per round, with the score, the decision and how long each Flux call took.
- `results/benchling.json`: the dry-run request.

Flux Fetch returned `502 fetch_failed` for the three rejected pages, which are neb.com video and FAQ pages. Lineage was still able to read them and return passages. The loop let Lineage decide, and the scorer rejected the passages because they did not contain the expected value.

## Run it

You need [uv](https://docs.astral.sh/uv/), a boat.dev API key and a Flux API key.

```bash
export BOAT_API_KEY=...
export FLUX_API_KEY=...
uv run run.py              # 10 rounds, then delete the sandbox
```

Without Benchling credentials this is a dry run: `results/benchling.json` holds the request and nothing is sent.

To create the entry in Benchling, register a [Benchling App](https://docs.benchling.com/docs/getting-started-benchling-apps), give it append access to a folder and set the four variables below. Benchling Apps are available on Enterprise tenants.

```bash
export BENCHLING_TENANT=your-tenant          # https://your-tenant.benchling.com
export BENCHLING_CLIENT_ID=...
export BENCHLING_CLIENT_SECRET=...
export BENCHLING_FOLDER_ID=lib_...
uv run run.py
```

`benchling.py` exchanges the client ID and secret for a short-lived token at `/oauth/token`, then posts the entry. `results/benchling.json` records the entry's ID and its URL in Benchling. It never contains a credential.

To run the harness locally, you need Python 3.9 or later:

```bash
cd harness
FLUX_API_KEY=... python3 loop.py 10
```

## Use it for your own protocol

- Replace `harness/protocol.jsonl` with your parameters: a question for Flux and the values that count as correct.
- Change the entry name and the first section in `harness/entry.json`. Add `schemaId` and `schemaFields` if your tenant uses an entry schema.

## Keys

`run.py` reads the keys from environment variables and passes them into the sandbox as environment variables, never as files. The sandbox is deleted at the end of the run and has `ttl_seconds=3600`, so boat.dev stops it after an hour if `run.py` exits early.
