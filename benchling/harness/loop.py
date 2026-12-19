"""Ground a Benchling notebook entry with Flux: research, edit entry.json, score, keep or revert.

    FLUX_API_KEY=... python3 loop.py 10

Each round takes the first parameter eval.py marks as missed and researches it with Flux:
Search finds candidate sources, Fetch checks a source has a real page, and Lineage returns the
passages that answer the question, with their character spans. The loop adds the passages to
entry.json as a list item, adds the source to the entry's Sources table, runs eval.py, and keeps
the edit only if the score rose. Every round is appended to results.jsonl. After the rounds,
benchling.py sends the entry to Benchling, or writes the request it would send (dry run).
Standard library only, Python 3.9 or later.
"""
import copy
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
ENTRY = HERE / "entry.json"
MIN_WORDS = 150  # a fetched page shorter than this is a stub or a block page: skip it
MAX_CHARS = 900  # keep each list item readable in the notebook
COLUMNS = ["Parameter", "Source URL", "Characters", "Flux request"]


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
    """Run eval.py. Returns (score, ids of missed parameters)."""
    out = subprocess.run([sys.executable, "eval.py"], cwd=HERE, capture_output=True, text=True,
                         check=True).stdout
    missed = [line.split()[1] for line in out.splitlines() if line.startswith("MISS ")]
    return float(out.rsplit("SCORE:", 1)[1]), missed


def cell(value):
    return {"inputValue": {"type": "text_value", "value": value}}


def add(entry, q, text, row):
    """Return a copy of entry with one list item and one Sources row added."""
    entry = copy.deepcopy(entry)
    parts = entry["parts"]
    table = next((p for p in parts if p.get("name") == "Sources"), None)
    if table is None:
        table = {"contentType": "unstructured_table", "name": "Sources",
                 "columnDefinitions": [{"name": c} for c in COLUMNS], "rows": []}
        parts.append(table)
    parts.insert(parts.index(table), {"contentType": "list_item", "listType": "BULLET",
                                      "text": f"{q['id']} {q['step']}: {text}"})
    table["rows"].append({"cells": [cell(v) for v in row]})
    return entry


def research(question, url):
    """Fetch, then Lineage, one source. Returns (passage text or None, sources row, log fields)."""
    log = {"url": url}
    status, page, log["fetch_ms"] = flux("fetch", {"url": url})
    log["fetch_words"] = len((page.get("markdown") or "").split())
    if status >= 500:
        # Fetch can fail on pages Lineage still reads (neb.com, December 2026): let Lineage decide.
        log["fetch_failed"] = status
    elif status != 200 or log["fetch_words"] < MIN_WORDS:
        log["skipped"] = f"fetch {status}, {log['fetch_words']} words"
        return None, None, log
    status, lin, log["lineage_ms"] = flux("lineage", {"url": url, "query": question})
    passages = (lin.get("results") or [])[:3]
    log.update(lineage_status=status, passages=len(passages), lineage_request=lin.get("request_id"))
    if not passages:
        return None, None, log
    text = " … ".join(" ".join(p["text"].split()) for p in passages)[:MAX_CHARS]
    spans = ", ".join(f"{p['span']['start']}-{p['span']['end']}" for p in passages if p.get("span"))
    return text, [url, spans, str(lin.get("request_id"))], log


def main(rounds):
    lines = (HERE / "protocol.jsonl").read_text().splitlines()
    params = {q["id"]: q for q in (json.loads(line) for line in lines if line.strip())}
    candidates = {}  # parameter id -> source URLs not tried yet
    best, missed = score()
    print(f"start SCORE {best:.4f}")
    with open(HERE / "results.jsonl", "a") as results:
        for i in range(1, rounds + 1):
            if not missed:
                print("every parameter grounded, stopping")
                break
            q = params[missed[0]]
            if q["id"] not in candidates:
                status, found, ms = flux("search", {"query": q["question"], "max_results": 5})
                candidates[q["id"]] = [r["url"] for r in found.get("results") or []]
                print(f"[{i}] search {q['id']}: {status}, {len(candidates[q['id']])} sources, {ms} ms")
            if not candidates[q["id"]]:
                print(f"[{i}] no sources left for {q['id']}, stopping")
                break
            url = candidates[q["id"]].pop(0)

            before = ENTRY.read_text()
            text, row, log = research(q["question"], url)
            if text:
                ENTRY.write_text(json.dumps(add(json.loads(before), q, text, [q["id"], *row]), indent=1,
                                            ensure_ascii=False) + "\n")
            new, new_missed = score()
            kept = new > best
            if kept:
                best, missed = new, new_missed
            else:
                ENTRY.write_text(before)  # revert
            row = {"round": i, "parameter": q["id"], "score": best, "kept": kept, **log}
            results.write(json.dumps(row) + "\n")
            print(f"[{i}] {q['id']} {'KEEP' if kept else 'revert'} SCORE {best:.4f}  {url}")
    print(f"final SCORE {best:.4f}")
    subprocess.run([sys.executable, "benchling.py"], cwd=HERE, check=True)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 10)
