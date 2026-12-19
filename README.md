# Workbooks

These are small experiments that run in [boat.dev](https://boat.dev) cloud sandboxes and research via the [Flux](https://fluxsearch.io) API.

Every workbook has an editable file, a script to score it, and a loop that edits the file, scores it, and only keeps edits if the score improved. Every workbook folder contains a README, a `run.py` script that sets up a sandbox, the harness that runs in the sandbox and the results from an actual run.

| Workbook | Question | Verdict | Run on boat.dev |
| --- | --- | --- | --- |
| [boat-autoresearch](boat-autoresearch/) | Can the loop answer five factual questions with cited passages? | Yes: 5 of 5 in 8 rounds (5 kept, 3 rejected) | 99 s, $0.0005 |
| [benchling](benchling/) | Can the loop draft a Benchling notebook entry in which five PCR parameters each cite a passage? | Yes: 5 of 5 in 8 rounds (5 kept, 3 rejected). The Benchling write was a dry run | 83 s, $0.0004 |
| [openmm](openmm/) | What is the largest timestep that conserves energy for rigid water? | Hypothesis of 2 to 4 fs falsified: conserved to at least 6 fs, fails by 7 fs | 25 min, $0.015 |
| [qutip](qutip/) | Does DRAG shorten the best pi pulse on a transmon? | Hypothesis held: 60 ns to 16 ns, error down about 5 times, coefficient within 1% of theory | 101 s, $0.0005 |

One hypothesis held and another was falsified, using the same method. Both are results. Every round is logged (whether kept or rejected) in each workbook's `results/results.jsonl` and shown in its README.

## Run one

```bash
cd qutip
export BOAT_API_KEY=...
export FLUX_API_KEY=...
uv run run.py
```

`run.py` provisions a sandbox (sandbox size specified at the top of each `run.py`), uploads the harness, runs the loop, downloads the `results/` folder and deletes the sandbox. It displays the time and the cost of the sandbox.

If you have the keys in Infisical:

```bash
infisical run --projectId <PROJECT_ID> --env <ENV> --path <PATH> -- uv run run.py
```
