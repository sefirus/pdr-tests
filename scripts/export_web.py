"""Export out/questions.db into the static data the web app loads.

Run after parse_questions.py and merge_answers.py:
    ./.venv/bin/python scripts/export_web.py

Outputs (app/public/data/):
  questions.json  {"sections": [...], "questions": [...]}  (see app/README or DATA.md)
  img/<sha>.webp  one file per unique image
"""
import io
import json
import os
import sqlite3

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "out", "questions.db")
DATA = os.path.join(ROOT, "app", "public", "data")
IMG = os.path.join(DATA, "img")

# Category extras by major section number. Sections 1..39 are common to every category.
CATEGORY_SECTIONS = {
    "A": range(40, 44),   # A1, A
    "B": range(44, 48),   # B1, B
    "C": range(48, 52),   # C1, C
    "D": range(52, 56),   # D1, D
    "E": range(56, 60),   # BE, C1E, CE, D1E, DE
    "T": range(60, 64),
}
CATEGORIES = [
    {"id": "A", "label": "A1, A"},
    {"id": "B", "label": "B1, B"},
    {"id": "C", "label": "C1, C"},
    {"id": "D", "label": "D1, D"},
    {"id": "E", "label": "BE, C1E, CE, D1E, DE"},
    {"id": "T", "label": "T"},
]


def section_meta(sid):
    major = int(sid.split(".")[0])
    if major <= 34:
        return "pdr", major, None       # chapter of the traffic rules (ПДР)
    if major <= 39:
        return "extra", None, None      # safe driving, law, first aid, ethics, Europrotocol
    cat = next(c for c, r in CATEGORY_SECTIONS.items() if major in r)
    return "category", None, cat


def webp(data):
    im = Image.open(io.BytesIO(data))
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=82, method=6)
    return buf.getvalue()


def main():
    con = sqlite3.connect(DB)
    os.makedirs(IMG, exist_ok=True)

    sections = []
    for sid, title, ord_ in con.execute("SELECT id, title, ord FROM sections ORDER BY ord"):
        group, chapter, cat = section_meta(sid)
        count = con.execute("SELECT count(*) FROM questions WHERE section_id=?", (sid,)).fetchone()[0]
        sections.append({"id": sid, "title": title, "group": group, "pdr_chapter": chapter,
                         "category": cat, "count": count})

    opts = {}
    for qid, n, text in con.execute("SELECT question_id, number, text FROM options ORDER BY question_id, number"):
        opts.setdefault(qid, []).append(text)
    imgs = {}
    for qid, sha in con.execute("SELECT question_id, sha FROM question_images ORDER BY question_id, position"):
        imgs.setdefault(qid, []).append(f"{sha}.webp")

    questions = []
    for qid, sid, n, text, ans in con.execute(
            "SELECT q.id, q.section_id, q.number, q.text, q.correct_option FROM questions q "
            "JOIN sections s ON s.id = q.section_id ORDER BY s.ord, q.number"):
        assert ans is not None, f"{qid} has no answer — run merge_answers.py first"
        q = {"id": qid, "s": sid, "n": n, "t": text, "o": opts[qid], "a": ans}
        if qid in imgs:
            q["img"] = imgs[qid]
        questions.append(q)

    written = skipped = 0
    for sha, data in con.execute("SELECT sha, data FROM images"):
        path = os.path.join(IMG, f"{sha}.webp")
        if os.path.exists(path):
            skipped += 1
            continue
        with open(path, "wb") as f:
            f.write(webp(data))
        written += 1

    with open(os.path.join(DATA, "questions.json"), "w", encoding="utf-8") as f:
        json.dump({"categories": CATEGORIES, "sections": sections, "questions": questions},
                  f, ensure_ascii=False, separators=(",", ":"))

    size = sum(os.path.getsize(os.path.join(IMG, x)) for x in os.listdir(IMG))
    print(f"sections={len(sections)} questions={len(questions)} images written={written} "
          f"cached={skipped} img_total={size / 1e6:.1f}MB "
          f"json={os.path.getsize(os.path.join(DATA, 'questions.json')) / 1e6:.2f}MB")


if __name__ == "__main__":
    main()
