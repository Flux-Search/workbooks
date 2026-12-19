"""Score entry.json against protocol.jsonl. The loop never edits this file.

    python3 eval.py      # prints MISS <id> for each ungrounded parameter, then SCORE: x.xxxx

entry.json is the request body for Benchling's POST /api/v3/entry. A parameter counts as
grounded when the entry has a list item that starts with its id and contains one of its expected
values, and the "Sources" table has a row for that id with an http(s) URL. An entry that
Benchling would reject (see problems()) scores 0.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
PART_TYPES = {"section", "header", "text", "list_item", "unstructured_table"}  # the ones the loop uses
SAME = str.maketrans({"μ": "µ", "–": "-", "—": "-", "˚": "°", "º": "°", "\u00a0": " "})


def norm(s):
    return s.translate(SAME).lower()


def problems(entry):
    """What Benchling's CreateEntryInput rules would reject. Empty list means valid."""
    out = []
    if not entry.get("name") or not entry.get("folderId"):
        out.append("name and folderId are required")
    parts = entry.get("parts")
    if parts is not None:
        if not parts:
            out.append("parts must not be empty")
        elif parts[0].get("contentType") != "section":
            out.append("the first part must be a section")
    for i, p in enumerate(parts or []):
        kind = p.get("contentType")
        if kind not in PART_TYPES:
            out.append(f"part {i}: unexpected contentType {kind!r}")
        elif kind in ("text", "header", "list_item") and not p.get("text"):
            out.append(f"part {i}: {kind} needs text")
        elif kind == "unstructured_table":
            cols = len(p.get("columnDefinitions") or [])
            rows = p.get("rows") or []
            if not p.get("name") or not cols or not rows:
                out.append(f"part {i}: a table needs a name, columns and at least one row")
            if any(len(r.get("cells") or []) != cols for r in rows):
                out.append(f"part {i}: every row needs one cell per column")
    return out


def sources(entry):
    """{parameter id: [urls]} from the Sources table."""
    found = {}
    for p in entry.get("parts") or []:
        if p.get("contentType") == "unstructured_table" and p.get("name") == "Sources":
            for row in p["rows"]:
                pid, url = (c["inputValue"]["value"] for c in row["cells"][:2])
                found.setdefault(pid, []).append(url)
    return found


def grounded(entry, q, cited):
    if not any(u.startswith(("http://", "https://")) for u in cited.get(q["id"], [])):
        return False
    items = [norm(p["text"]) for p in entry.get("parts") or []
             if p.get("contentType") == "list_item" and p["text"].startswith(q["id"] + " ")]
    pats = [rf"(?<![\d.]){re.escape(norm(a))}(?!\d)" for a in q["answer_any"]]
    return any(re.search(pat, t) for pat in pats for t in items)


def main():
    lines = (HERE / "protocol.jsonl").read_text().splitlines()
    params = [json.loads(line) for line in lines if line.strip()]
    entry = json.loads((HERE / "entry.json").read_text())
    bad = problems(entry)
    for b in bad:
        print("INVALID", b)
    cited = sources(entry)
    hits = 0
    for q in params:
        if not bad and grounded(entry, q, cited):
            hits += 1
        else:
            print("MISS", q["id"])
    print(f"SCORE: {hits / len(params):.4f}")


if __name__ == "__main__":
    main()
