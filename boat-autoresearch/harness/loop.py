"""A minimal autoresearch loop: research, edit one file, score, keep or revert.

    FLUX_API_KEY=... python3 loop.py 8

Each iteration takes the first question eval.py marks as missed and researches it with Flux:
Search finds candidate sources, Fetch checks a source has a real page, and Lineage returns the
passages that answer the question, with their character spans. The loop appends the passages
to notes.md (the one editable file), runs eval.py, and keeps the edit only if the score rose.
Every iteration is appended to results.jsonl. Standard library only, Python 3.9 or later.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://fluxsearch.io/api/v1"
HERE = Path(__file__).parent
NOTES = HERE / "notes.md"
MIN_WORDS = 150  # a fetched page shorter than this is a stub or a block page: skip it


def flux(path, body):
    """POST to the Flux API. Returns (status, json body, milliseconds)."""
    req = urllib.request.Request(
        f"{API}/{path}", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {os.environ['FLUX_API_KEY']}",
                 "Content-Type": "application/json"})
    t = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            status, data = r.status, json.load(r)
    except urllib.error.HTTPError as e:
        status, data = e.code, {}
    return status, data, int((time.monotonic() - t) * 1000)


def score():
    """Run eval.py. Returns (score, ids of missed questions)."""
    out = subprocess.run([sys.executable, "eval.py"], cwd=HERE, capture_output=True, text=True,
                         check=True).stdout
    missed = [line.split()[1] for line in out.splitlines() if line.startswith("MISS ")]
    return float(out.rsplit("SCORE:", 1)[1]), missed


def research(question, url):
    """Fetch, then Lineage, one source. Returns (notes section body or None, log fields)."""
    log = {"url": url}
    status, page, log["fetch_ms"] = flux("fetch", {"url": url})
    log["fetch_words"] = len((page.get("markdown") or "").split())
    if status != 200 or log["fetch_words"] < MIN_WORDS:
        log["skipped"] = f"fetch {status}, {log['fetch_words']} words"
        return None, log
    status, lin, log["lineage_ms"] = flux("lineage", {"url": url, "query": question})
    passages = (lin.get("results") or [])[:2]
    log.update(lineage_status=status, passages=len(passages), lineage_request=lin.get("request_id"))
    if not passages:
        return None, log
    lines = [f"> {p['text'].strip()}" for p in passages]
    spans = ", ".join(f"{p['span']['start']}-{p['span']['end']}" for p in passages if p.get("span"))
    lines.append(f"Source: {url} (chars {spans}; Flux request {lin.get('request_id')})")
    return "\n\n".join(lines), log


def main(iterations):
    lines = (HERE / "questions.jsonl").read_text().splitlines()
    questions = {q["id"]: q for q in (json.loads(line) for line in lines if line.strip())}
    candidates = {}  # question id -> source URLs not tried yet
    best, missed = score()
    print(f"start SCORE {best:.4f}")
    with open(HERE / "results.jsonl", "a") as results:
        for i in range(1, iterations + 1):
            if not missed:
                print("every question answered, stopping")
                break
            q = questions[missed[0]]
            if q["id"] not in candidates:
                status, found, ms = flux("search", {"query": q["question"], "max_results": 5})
                candidates[q["id"]] = [r["url"] for r in found.get("results") or []]
                print(f"[{i}] search {q['id']}: {status}, {len(candidates[q['id']])} sources, {ms} ms")
            if not candidates[q["id"]]:
                print(f"[{i}] no sources left for {q['id']}, stopping")
                break
            url = candidates[q["id"]].pop(0)

            before = NOTES.read_text()
            section, log = research(q["question"], url)
            if section:
                NOTES.write_text(f"{before.rstrip()}\n\n## {q['id']}: {q['question']}\n\n{section}\n")
            new, new_missed = score()
            kept = new > best
            if kept:
                best, missed = new, new_missed
            else:
                NOTES.write_text(before)  # revert
            row = {"iteration": i, "question": q["id"], "score": best, "kept": kept, **log}
            results.write(json.dumps(row) + "\n")
            print(f"[{i}] {q['id']} {'KEEP' if kept else 'revert'} SCORE {best:.4f}  {url}")
    print(f"final SCORE {best:.4f}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
