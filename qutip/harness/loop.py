"""Autoresearch loop: research with Flux, then edit config.json, score it, keep or revert.

    FLUX_API_KEY=... python3 loop.py 16

1. Research. For each question in RESEARCH, Flux Search finds sources, Fetch skips stubs and block
   pages, and Lineage returns the passages that answer it. They go to sources.md with their URLs.
2. Rounds. Each round changes one knob in config.json (the one editable file) by one step, runs
   eval.py, and keeps the change only if SCORE rose. A knob whose step fails both ways has its
   step halved. Every round is appended to results.jsonl.
3. Check. `eval.py --sweep` tests the hypothesis with the best config, then this script plots
   the score per round to progress.png.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
CONFIG = HERE / "config.json"
API = "https://fluxsearch.io/api/v1"

# Knobs the loop may change, with their first step and allowed range.
KNOBS = {
    "duration_ns": {"step": 4.0, "min": 2.0, "max": 80.0},
    "drag_beta": {"step": 0.4, "min": -3.0, "max": 3.0},
    "amp_scale": {"step": 0.02, "min": 0.8, "max": 1.2},
}
RESEARCH = [
    ("DRAG pulse leakage transmon weakly nonlinear qubit Motzoi",
     "What quadrature correction does DRAG add to suppress leakage, and how does it scale with anharmonicity?"),
    ("Gambetta Motzoi analytic control methods weakly nonlinear qubit Y-only correction half derivative",
     "Without a drive detuning, what derivative coefficient should the second quadrature use?"),
    ("transmon single qubit gate error T1 T2 coherence limit average gate fidelity",
     "How does coherence-limited gate error depend on gate time, T1 and T2?"),
]


def flux(path, body):
    req = urllib.request.Request(
        f"{API}/{path}", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {os.environ['FLUX_API_KEY']}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}


def research():
    """Search, Fetch, Lineage for each question. Writes sources.md."""
    lines = ["# Sources\n", "Found and read with Flux Search, Fetch and Lineage by loop.py.\n"]
    for query, question in RESEARCH:
        _, found = flux("search", {"query": query, "max_results": 5})
        lines.append(f"\n## {question}\n")
        for hit in found.get("results") or []:
            status, page = flux("fetch", {"url": hit["url"]})
            if status != 200 or len((page.get("markdown") or "").split()) < 150:
                continue  # stub, block page or failed fetch: try the next source
            _, lin = flux("lineage", {"url": hit["url"], "query": question})
            passages = (lin.get("results") or [])[:3]
            if not passages:
                continue
            lines += [f"> {p['text'].strip()}\n" for p in passages]
            lines.append(f"Source: [{hit.get('title') or hit['url']}]({hit['url']})\n")
            print(f"research: {question[:60]}... <- {hit['url']}")
            break
    (HERE / "sources.md").write_text("\n".join(lines))


def score():
    """SCORE from eval.py. An eval that fails scores 0, so the round is rejected."""
    run = subprocess.run([sys.executable, "eval.py"], cwd=HERE, capture_output=True, text=True, check=False)
    if run.returncode != 0 or "SCORE:" not in run.stdout:
        print("eval.py failed; scoring this round 0")
        return 0.0
    return float(run.stdout.rsplit("SCORE:", 1)[1])


def rounds(n):
    cfg = json.loads(CONFIG.read_text())
    best = score()
    history = [{"round": 0, "config": cfg, "score": best, "kept": True}]
    print(f"round 0  SCORE {best:.6f}  {cfg}")
    steps = {k: v["step"] for k, v in KNOBS.items()}
    direction = {k: 1 for k in KNOBS}
    failed = {k: 0 for k in KNOBS}
    order = list(KNOBS)
    for r in range(1, n + 1):
        knob = order[(r - 1) % len(order)]
        trial = dict(cfg)
        lim = KNOBS[knob]
        for _ in range(2):  # at the edge of its range, a knob steps the other way
            trial[knob] = round(min(lim["max"], max(lim["min"], cfg[knob] + direction[knob] * steps[knob])), 6)
            if trial[knob] != cfg[knob]:
                break
            direction[knob] *= -1
        CONFIG.write_text(json.dumps(trial))
        t = time.monotonic()
        new = score()
        kept = new > best
        if kept:
            cfg, best, failed[knob] = trial, new, 0
        else:
            CONFIG.write_text(json.dumps(cfg))  # revert
            direction[knob] *= -1
            failed[knob] += 1
            if failed[knob] == 2:  # worse both ways: search closer in
                steps[knob] /= 2
                failed[knob] = 0
        history.append({"round": r, "knob": knob, "config": trial, "score": new, "kept": kept,
                        "best": best, "seconds": round(time.monotonic() - t, 1)})
        print(f"round {r}  {knob}={trial[knob]}  SCORE {new:.6f}  {'KEEP' if kept else 'revert'}")
    with open(HERE / "results.jsonl", "w") as f:
        f.writelines(json.dumps(h) + "\n" for h in history)
    return history


def plot(history):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 3.5))
    kept = [h for h in history if h["kept"]]
    ax.semilogy([h["round"] for h in history], [1 - h["score"] for h in history], "x", color="0.6",
                label="tried")
    ax.semilogy([h["round"] for h in kept], [1 - h["score"] for h in kept], "o-", label="kept")
    ax.set(xlabel="round", ylabel="gate error, 1 - F", title="Autoresearch rounds")
    ax.legend()
    fig.tight_layout()
    fig.savefig(HERE / "progress.png", dpi=120)


if __name__ == "__main__":
    research()
    history = rounds(int(sys.argv[1]) if len(sys.argv) > 1 else 16)
    plot(history)
    subprocess.run([sys.executable, "eval.py", "--sweep"], cwd=HERE, check=True)
