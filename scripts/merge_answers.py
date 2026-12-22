"""Merge the two independent answer-key reads into out/questions.db.

Run after parse_questions.py (which recreates the DB with correct_option NULL):
    ./.venv/bin/python scripts/merge_answers.py

Inputs: source/answers_visual.csv (visual transcription), source/answers_ocr.csv
(Tesseract + template OCR). Where they agree the answer is accepted; every
disagreement must be resolved in RESOLVED below (checked by eye on zoomed
crops of the scan) or the script fails.
"""
import csv
import os
import json
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "out", "questions.db")
JSON = os.path.join(ROOT, "out", "questions.json")

# question_id -> (answer, note). Reviewed 2026-12-22 against zoomed cell crops.
RESOLVED = {
    # Tesseract misread a clean serif "1" as 4 (template read and visual read agree on 1)
    "1:32": (1, "ocr misread 1->4"), "1:44": (1, "ocr misread 1->4"),
    "6:17": (1, "ocr misread 1->4"), "14:44": (1, "ocr misread 1->4"),
    "33:339": (1, "ocr misread 1->4"), "35:165": (1, "ocr misread 1->4"),
    "40:28": (1, "ocr misread 1->4"), "48:77": (1, "ocr misread 1->4"),
    "49:16": (1, "ocr misread 1->4"),
    # Tesseract misread a clean 5 as 3
    "2:23": (5, "ocr misread 5->3"), "11:22": (5, "ocr misread 5->3"),
    "13:9": (5, "ocr misread 5->3"), "33:199": (5, "ocr misread 5->3"),
    "56:2": (5, "ocr misread 5->3"),
    # faint page 11 — visual read confirmed on zoomed crops
    "54:20": (1, "faint p11, ocr empty"), "54:24": (1, "faint p11, ocr empty"),
    "54:32": (4, "faint p11, ocr read 7"), "55:24": (2, "faint p11, ocr read 3"),
    "56:17": (1, "faint p11, ocr empty"), "56:20": (3, "faint p11, ocr read 2"),
    "58:2": (3, "faint p11, ocr read 5"), "60:16": (4, "faint p11, ocr read 1"),
    "62:1": (1, "faint p11, ocr read 2"), "62:4": (3, "faint p11, ocr read 8"),
    "62:6": (4, "faint p11, ocr read 1"), "62:16": (1, "faint p11, ocr read 7"),
    # glyph too faded to read; decided by the question content (see note)
    "53:37": (3, "faded glyph (top of a 3); both reads said 2; content: tyres are tube/tubeless"),
    "53:39": (4, "faded stem; visual 4, ocr 1; content: overfilled oil foams -> oil starvation"),
}


def load(path, sections):
    out = {}
    for r in csv.DictReader(open(path, encoding="utf-8")):
        qid = f"{sections[int(r['section_ordinal']) - 1]}:{int(r['question'])}"
        out[qid] = int(r["answer"]) if r["answer"].strip().isdigit() else None
    return out


def main():
    con = sqlite3.connect(DB)
    sections = [s for (s,) in con.execute("SELECT id FROM sections ORDER BY ord")]
    nopt = dict(con.execute("SELECT question_id, count(*) FROM options GROUP BY question_id"))
    vis = load(os.path.join(ROOT, "source", "answers_visual.csv"), sections)
    ocr = load(os.path.join(ROOT, "source", "answers_ocr.csv"), sections)

    errors, rows = [], []
    for qid in nopt:
        if qid in RESOLVED:
            ans, note = RESOLVED[qid]
            src = "reviewed"
        elif qid in vis and vis[qid] == ocr.get(qid):
            ans, note, src = vis[qid], None, "agreed"
        else:
            errors.append(f"{qid}: visual={vis.get(qid)} ocr={ocr.get(qid)} (unresolved)")
            continue
        if not 1 <= ans <= nopt[qid]:
            errors.append(f"{qid}: answer {ans} out of range 1..{nopt[qid]}")
        rows.append((ans, src, note, qid))
    extra = (vis.keys() | ocr.keys()) - nopt.keys()
    errors += [f"{q}: in answer key but not in questions" for q in sorted(extra)]
    if errors:
        print("\n".join(errors))
        sys.exit(1)

    for col, typ in (("answer_source", "TEXT"), ("answer_note", "TEXT")):
        if col not in [c[1] for c in con.execute("PRAGMA table_info(questions)")]:
            con.execute(f"ALTER TABLE questions ADD COLUMN {col} {typ}")
    con.executemany("UPDATE questions SET correct_option=?, answer_source=?, answer_note=? WHERE id=?", rows)
    con.commit()
    n = con.execute("SELECT count(*), sum(correct_option IS NULL), sum(answer_source='reviewed') FROM questions").fetchone()
    ans = {q: (a, src, note) for a, src, note, q in rows}
    js = json.load(open(JSON, encoding="utf-8"))
    for sec in js:
        for q in sec["questions"]:
            q["correct_option"], q["answer_source"], q["answer_note"] = ans[q["id"]]
    json.dump(js, open(JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"questions={n[0]} missing={n[1]} agreed={n[0] - n[2]} reviewed={n[2]}")


if __name__ == "__main__":
    main()
