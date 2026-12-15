"""Score notes.md against questions.jsonl. The loop never edits this file.

    python3 eval.py      # prints MISS <id> for each unanswered question, then SCORE: x.xxxx

A question counts as answered when notes.md has a section "## <id>: ..." that contains one of
its expected answers (whole words, any case) and a "Source: http..." line.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent


def sections(text):
    """{question id: section body} for every "## <id>: ..." heading."""
    parts = re.split(r"^## (\w+):.*$", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


def answered(body, answers):
    has_answer = any(re.search(rf"\b{re.escape(a)}\b", body, re.IGNORECASE) for a in answers)
    return has_answer and re.search(r"^Source: https?://", body, re.MULTILINE) is not None


def main():
    questions = [json.loads(line) for line in (HERE / "questions.jsonl").read_text().splitlines() if line.strip()]
    found = sections((HERE / "notes.md").read_text())
    hits = 0
    for q in questions:
        if answered(found.get(q["id"], ""), q["answer_any"]):
            hits += 1
        else:
            print("MISS", q["id"])
    print(f"SCORE: {hits / len(questions):.4f}")


if __name__ == "__main__":
    main()
