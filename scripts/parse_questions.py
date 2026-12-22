#!/usr/bin/env python3
"""Parse the Ukrainian driving-theory question bank PDF into SQLite + JSON.

Usage: ./.venv/bin/python parse_questions.py [pdf] [--no-images]
Outputs: out/questions.db, out/questions.json, out/parse_report.txt, out/images/*
"""
import hashlib
import json
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict

import pymupdf

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF = os.path.join(HERE, "source", "questions-2025-09-04.pdf")
OUT = os.path.join(HERE, "out")
IMG_DIR = os.path.join(OUT, "images")

CYR_UP = "А-ЯЁІЇЄҐ"
RE_HEADER = re.compile(r"^(\d+(?:\.\d+)?)\.\s*(.*)$")
RE_QUESTION = re.compile(r"^(\d+)\.(?!\d)\s*(.*)$")
RE_OPTION_DOT = re.compile(r"^(\d)\.\s+(\S.*)$")  # quirk: "1. Дозволено." instead of "1)"
RE_CAPTION = re.compile(r"^[\d.\s,]+$")  # bold sign-number captions under images, e.g. "5.34   5.53"
RE_OPTION = re.compile(r"^(\d+)\)\s*(.*)$")
IMAGE_WORDS = re.compile(r"малюнк|зображен|наведен", re.I)

ROW_TOL = 3.0  # pt: lines whose vertical centres differ less than this form one visual row


def norm(s):
    return re.sub(r"\s+", " ", s.replace(" ", " ")).strip()


def is_caps_title(s):
    """True if s has Cyrillic/Latin letters and none of them are lowercase."""
    letters = [c for c in s if c.isalpha()]
    return bool(letters) and all(not c.islower() for c in letters) and sum(c.isalpha() for c in s) >= 3


FALLBACK_PAGES = []
OVERLAYS = []  # (page, xref, bbox) of overlay images skipped


def image_placements(page):
    """[(xref, bbox)] for images drawn on the page, in content-stream order.

    page.get_image_info(xrefs=True) costs ~2 s/page here because every page's
    resources list all ~1100 images. Instead pair the image names used by
    "/ImN Do" in the content stream with the image bboxes of get_bboxlog()
    (both in drawing order); fall back to get_image_info if counts disagree.
    """
    doc = page.parent
    names = {x[7]: x[0] for x in page.get_images(full=True)}
    content = b"".join(doc.xref_stream(x) or b"" for x in page.get_contents())
    dos = [names[n.decode("latin-1")] for n in re.findall(rb"/([^\s/<>\[\]()]+)\s+Do\b", content)
           if n.decode("latin-1") in names]
    boxes = [b for kind, b in page.get_bboxlog() if "image" in kind]
    if len(dos) == len(boxes):
        return list(zip(dos, boxes))
    FALLBACK_PAGES.append(page.number + 1)
    return [(ii["xref"], ii["bbox"]) for ii in page.get_image_info(xrefs=True)]


# ---------------------------------------------------------------- page items
def page_items(page):
    """Return reading-ordered items: ('text', y, kind, text) / ('img', y, [img dicts])."""
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    d = page.get_text("dict", flags=flags)
    lines = []
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for ln in b["lines"]:
            spans = [s for s in ln["spans"] if s["text"]]
            if not spans or not "".join(s["text"] for s in spans).strip():
                continue
            fonts = [s["font"] for s in spans if s["text"].strip()]
            if all(f.startswith("Calibri") for f in fonts):
                continue  # page-number header
            x0, y0, x1, y1 = ln["bbox"]
            nb = sum(len(s["text"].strip()) for s in spans if "Bold" in s["font"])
            nr = sum(len(s["text"].strip()) for s in spans if "Bold" not in s["font"])
            lines.append({"x": x0, "y0": y0, "y1": y1, "yc": (y0 + y1) / 2,
                          "text": "".join(s["text"] for s in spans),
                          "nb": nb, "nr": nr, "fonts": fonts})
    # group into visual rows
    lines.sort(key=lambda l: (l["yc"], l["x"]))
    rows = []
    for ln in lines:
        if rows and abs(rows[-1][-1]["yc"] - ln["yc"]) < ROW_TOL:
            rows[-1].append(ln)
        else:
            rows.append([ln])
    items = []
    for r in rows:
        r.sort(key=lambda l: l["x"])
        text = norm(" ".join(l["text"] for l in r))
        # bare page number at top of page (non-Calibri fallback)
        if r[0]["y0"] < 45 and re.fullmatch(r"\d{1,3}", text):
            continue
        # row is bold if most of its characters are bold ("27." may be regular, "1)" may be bold)
        bold = sum(l["nb"] for l in r) > sum(l["nr"] for l in r)
        mixed = len({("Bold" in f) for l in r for f in l["fonts"]}) > 1
        items.append({"t": "text", "y": r[0]["y0"], "y1": max(l["y1"] for l in r),
                      "x": r[0]["x"], "bold": bold, "mixed": mixed, "text": text, "marker": False})
    # images, grouped side-by-side
    imgs = []
    for xref, bbox in image_placements(page):
        x0, y0, x1, y1 = bbox
        if xref <= 0 or (x1 - x0) < 2 or (y1 - y0) < 2:
            continue
        if (x1 - x0) <= 15 and (y1 - y0) <= 15 and x0 < 100:
            # tiny image of an option label ("1)", "2)" rendered as picture, p446):
            # mark the text row it sits on as the start of a new option
            for it in items:
                if it["y"] < y1 and it["y1"] > y0 and not it["bold"]:
                    it["marker"] = True
                    break
            else:
                imgs.append({"xref": xref, "bbox": (x0, y0, x1, y1)})
            continue
        imgs.append({"xref": xref, "bbox": (x0, y0, x1, y1)})
    # drop small overlays drawn on top of a larger picture (logo/plate redaction blobs, p82/p243)
    def inside(a, b):
        return a is not b and b[0] - 1 <= a[0] and b[1] - 1 <= a[1] and a[2] <= b[2] + 1 and a[3] <= b[3] + 1 \
            and (a[2] - a[0]) * (a[3] - a[1]) < (b[2] - b[0]) * (b[3] - b[1])
    overlays = [im for im in imgs if any(inside(im["bbox"], o["bbox"]) for o in imgs)]
    for im in overlays:
        OVERLAYS.append((page.number + 1, im["xref"], [round(v) for v in im["bbox"]]))
    imgs = [im for im in imgs if im not in overlays]
    imgs.sort(key=lambda i: (i["bbox"][1], i["bbox"][0]))
    groups = []
    for im in imgs:
        g = groups[-1] if groups else None
        if g and im["bbox"][1] < g["y1"] - 2:  # vertical overlap -> same row
            g["imgs"].append(im)
            g["y1"] = max(g["y1"], im["bbox"][3])
        else:
            groups.append({"t": "img", "y": im["bbox"][1], "y1": im["bbox"][3], "imgs": [im]})
    for g in groups:
        # sub-rows: an image starts a new sub-row if its top is below the middle of the
        # sub-row's first image; then top-to-bottom by sub-row, left-to-right within it
        subrows = []
        for im in sorted(g["imgs"], key=lambda i: i["bbox"][1]):
            if subrows:
                f = subrows[-1][0]["bbox"]
                if im["bbox"][1] < (f[1] + f[3]) / 2:
                    subrows[-1].append(im)
                    continue
            subrows.append([im])
        g["imgs"] = [im for sr in subrows for im in sorted(sr, key=lambda i: i["bbox"][0])]
        g["x"] = min(i["bbox"][0] for i in g["imgs"])
    items.extend(groups)
    items.sort(key=lambda it: (it["y"], 0 if it["t"] == "text" else 1, it["x"]))
    return items


# ---------------------------------------------------------------- images
class ImageStore:
    def __init__(self, doc, write=True):
        self.doc = doc
        self.write = write
        self.by_xref = {}
        self.meta = {}  # sha -> (path, w, h, mime, bytes)

    def get(self, xref):
        if xref in self.by_xref:
            return self.by_xref[xref]
        doc = self.doc
        base = doc.extract_image(xref)
        raw = base["image"]
        sha = hashlib.sha1(raw).hexdigest()[:16]
        if sha not in self.meta:
            ext = base["ext"].lower()
            smask = base.get("smask", 0)
            cs = base.get("colorspace", 3)
            if ext in ("png", "jpeg", "jpg") and not smask and cs in (1, 3):
                data, ext = raw, ("jpg" if ext == "jpeg" else ext)
            else:
                pix = pymupdf.Pixmap(doc, xref)
                if pix.colorspace is None or pix.colorspace.n not in (1, 3):
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                if smask:
                    try:
                        mask = pymupdf.Pixmap(doc, smask)
                        pix = pymupdf.Pixmap(pix, mask)
                    except Exception as e:  # keep image without alpha
                        print(f"warn: smask {smask} for xref {xref}: {e}")
                data, ext = pix.tobytes("png"), "png"
            rel = f"images/{sha}.{ext}"
            if self.write:
                path = os.path.join(OUT, rel)
                if not os.path.exists(path):
                    with open(path, "wb") as f:
                        f.write(data)
            mime = "image/jpeg" if ext == "jpg" else f"image/{ext}"
            self.meta[sha] = (rel, base["width"], base["height"], mime, data)
        self.by_xref[xref] = sha
        return sha


# ---------------------------------------------------------------- parse
def parse(doc, store, log):
    sections, questions = [], []
    sec = q = None
    state = "pre"  # pre | header | qtext | options
    for page in doc:
        pno = page.number + 1
        for it in page_items(page):
            if it["t"] == "img":
                shas = [store.get(im["xref"]) for im in it["imgs"]]
                if q is None or state in ("pre", "header"):
                    log["orphan_images"].append((pno, shas))
                    continue
                if state == "options" and q["options"] and not q["options"][-1]["text"] \
                        and q["options"][-1]["image"] is None and len(shas) == 1:
                    q["options"][-1]["image"] = shas[0]
                    log["option_images"].append((q["id"], q["options"][-1]["number"], pno))
                    continue
                if state == "options":
                    log["late_images"].append((q["id"], pno, len(shas)))
                for s in shas:
                    q["images"].append(s)
                continue

            text, bold = it["text"], it["bold"]
            if it["mixed"]:
                log["mixed_rows"].append((pno, text[:90]))
            if bold:
                m = RE_HEADER.match(text)
                if m and is_caps_title(m.group(2)):
                    sid = m.group(1)
                    sec = {"id": sid, "number": sid, "title": norm(m.group(2)), "page_start": pno,
                           "ord": len(sections) + 1, "questions": []}
                    sections.append(sec)
                    q, state = None, "header"
                    continue
                if state == "header" and is_caps_title(text):
                    sec["title"] = norm(sec["title"] + " " + text)
                    continue
                if state == "pre":
                    continue  # document title
                m = RE_QUESTION.match(text)
                if m:
                    num = int(m.group(1))
                    q = {"id": f"{sec['id']}:{num}", "section_id": sec["id"], "number": num,
                         "text": m.group(2), "page": pno, "images": [], "options": []}
                    sec["questions"].append(q)
                    questions.append(q)
                    state = "qtext"
                    continue
                if state == "qtext" and RE_CAPTION.match(text):
                    log["captions"].append((q["id"], pno, text))
                    q.setdefault("captions", []).append(text)
                    continue
                if state == "qtext":
                    q["text"] = norm(q["text"] + " " + text)
                    continue
                if state == "options":
                    log["bold_in_options"].append((q["id"], pno, text[:90]))
                    q["options"][-1]["text"] = norm(q["options"][-1]["text"] + " " + text)
                    continue
                log["unhandled"].append((pno, "B", text[:90]))
                continue
            # regular
            if state == "pre":
                continue
            if it["marker"] and q is not None and state in ("qtext", "options"):
                q["options"].append({"number": len(q["options"]) + 1, "text": text, "image": None})
                log["image_option_labels"].append((q["id"], len(q["options"]), pno))
                state = "options"
                continue
            m = RE_OPTION.match(text)
            md = RE_OPTION_DOT.match(text)
            if not m and md and q is not None and state in ("qtext", "options") \
                    and int(md.group(1)) == len(q["options"]) + 1:
                m = md
                log["dot_options"].append((q["id"], pno, text[:60]))
            if m and q is not None and state in ("qtext", "options"):
                q["options"].append({"number": int(m.group(1)), "text": norm(m.group(2)), "image": None})
                state = "options"
                continue
            if state == "options":
                q["options"][-1]["text"] = norm(q["options"][-1]["text"] + " " + text)
            elif state == "qtext":
                log["regular_in_qtext"].append((q["id"], pno, text[:90]))
                q["text"] = norm(q["text"] + " " + text)
            else:
                log["unhandled"].append((pno, "R", text[:90]))
    return sections, questions


# ---------------------------------------------------------------- validate
def validate(sections, questions, store, log):
    out = []
    p = out.append
    p("PARSE REPORT\n============\n")
    p("Per-section question counts:")
    viol = []
    for s in sections:
        nums = [q["number"] for q in s["questions"]]
        n = len(nums)
        p(f"  {s['id']:>5}  {n:4d}  p{s['page_start']:<4} {s['title']}")
        c = Counter(nums)
        dupes = sorted(k for k, v in c.items() if v > 1)
        missing = sorted(set(range(1, max(nums, default=0) + 1)) - set(nums))
        order_bad = nums != sorted(nums)
        if dupes or missing or order_bad or (nums and nums[0] != 1):
            viol.append(f"  {s['id']}: dupes={dupes} missing={missing} out_of_order={order_bad}")
    p("\nNumbering violations (expected 1..N):")
    out.extend(viol or ["  none"])

    def section(title, rows):
        p(f"\n{title} ({len(rows)}):")
        out.extend(f"  {r}" for r in rows) if rows else p("  none")

    few = [f"{q['id']} p{q['page']} options={len(q['options'])}" for q in questions if len(q["options"]) < 2]
    section("Questions with <2 options", few)
    badnum = [f"{q['id']} p{q['page']} {[o['number'] for o in q['options']]}" for q in questions
              if [o["number"] for o in q["options"]] != list(range(1, len(q["options"]) + 1))]
    section("Options not numbered 1..k", badnum)
    empty = [f"{q['id']} p{q['page']} question text empty" for q in questions if not q["text"]]
    empty += [f"{q['id']} p{q['page']} option {o['number']} empty" for q in questions for o in q["options"]
              if not o["text"] and not o["image"]]
    section("Empty texts", empty)
    noimg = []
    for q in questions:
        blob = q["text"] + " " + " ".join(o["text"] for o in q["options"])
        if IMAGE_WORDS.search(blob) and not q["images"] and not any(o["image"] for o in q["options"]):
            w = IMAGE_WORDS.search(blob).group(0)
            noimg.append(f"{q['id']} p{q['page']} [{w}] {q['text'][:80]}")
    section("WARNING mentions image words but has no images (mostly 'наведених' = 'listed')", noimg)
    section("WARNING images attached after options started (question_id, page, n)", log["late_images"])
    section("Option-only images (question_id, option, page)", log["option_images"])
    section("Orphan images (before any question)", log["orphan_images"])
    section("Overlay images skipped (small image drawn inside a larger one: page, xref, bbox)", OVERLAYS)
    section("QUIRK option labels drawn as tiny images (question_id, option, page)", log["image_option_labels"])
    section("QUIRK options numbered '1.' instead of '1)' (question_id, page, text)", log["dot_options"])
    section("Bold numeric captions under images, dropped from text (question_id, page, text)", log["captions"])
    section("Bold rows inside options (appended to last option)", log["bold_in_options"])
    section("Regular rows inside question text (appended to question)", log["regular_in_qtext"])
    section("Rows with mixed bold/regular fonts", log["mixed_rows"])
    section("Unhandled rows", log["unhandled"])

    placed = sum(len(q["images"]) for q in questions) + sum(1 for q in questions for o in q["options"] if o["image"])
    p("\nTotals:")
    p(f"  sections:       {len(sections)}")
    p(f"  questions:      {len(questions)}")
    p(f"  options:        {sum(len(q['options']) for q in questions)}")
    p(f"  images placed:  {placed}")
    p(f"  unique xrefs:   {len(store.by_xref)}")
    p(f"  unique images:  {len(store.meta)} (by sha1 of bytes)")
    p(f"  pages using slow get_image_info fallback: {FALLBACK_PAGES or 'none'}")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- output
def write_outputs(sections, questions, store):
    db = os.path.join(OUT, "questions.db")
    if os.path.exists(db):
        os.remove(db)
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE sections(id TEXT PRIMARY KEY, number TEXT, title TEXT, page_start INT, ord INT);
    CREATE TABLE questions(id TEXT PRIMARY KEY, section_id TEXT REFERENCES sections(id), number INT,
                           text TEXT, page INT, correct_option INT NULL);
    CREATE TABLE options(question_id TEXT REFERENCES questions(id), number INT, text TEXT,
                         image_sha TEXT NULL, PRIMARY KEY(question_id, number));
    CREATE TABLE images(sha TEXT PRIMARY KEY, path TEXT, width INT, height INT, mime TEXT, data BLOB);
    CREATE TABLE question_images(question_id TEXT REFERENCES questions(id), sha TEXT REFERENCES images(sha),
                                 position INT);
    """)
    con.executemany("INSERT INTO sections VALUES(?,?,?,?,?)",
                    [(s["id"], s["number"], s["title"], s["page_start"], s["ord"]) for s in sections])
    con.executemany("INSERT INTO questions VALUES(?,?,?,?,?,NULL)",
                    [(q["id"], q["section_id"], q["number"], q["text"], q["page"]) for q in questions])
    con.executemany("INSERT OR REPLACE INTO options VALUES(?,?,?,?)",
                    [(q["id"], o["number"], o["text"], o["image"]) for q in questions for o in q["options"]])
    con.executemany("INSERT INTO images VALUES(?,?,?,?,?,?)",
                    [(sha, *m) for sha, m in store.meta.items()])
    con.executemany("INSERT INTO question_images VALUES(?,?,?)",
                    [(q["id"], sha, i + 1) for q in questions for i, sha in enumerate(q["images"])])
    con.commit()
    con.close()

    path = lambda sha: store.meta[sha][0] if sha else None
    js = [{"id": s["id"], "number": s["number"], "title": s["title"], "page_start": s["page_start"],
           "questions": [{"id": q["id"], "number": q["number"], "text": q["text"], "page": q["page"],
                          "images": [path(x) for x in q["images"]],
                          "options": [{"number": o["number"], "text": o["text"], "image": path(o["image"])}
                                      for o in q["options"]],
                          "correct_option": None} for q in s["questions"]]}
          for s in sections]
    with open(os.path.join(OUT, "questions.json"), "w", encoding="utf-8") as f:
        json.dump(js, f, ensure_ascii=False, indent=1)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    pdf = args[0] if args else PDF
    os.makedirs(IMG_DIR, exist_ok=True)
    doc = pymupdf.open(pdf)
    store = ImageStore(doc, write="--no-images" not in sys.argv)
    log = defaultdict(list)
    sections, questions = parse(doc, store, log)
    dupe_ids = [k for k, v in Counter(q["id"] for q in questions).items() if v > 1]
    if dupe_ids:
        print("WARNING duplicate question ids (later ones dropped from DB):", dupe_ids)
        seen, uniq = set(), []
        for q in questions:
            if q["id"] not in seen:
                seen.add(q["id"]); uniq.append(q)
        questions = uniq
        for s in sections:
            keep = {id(x) for x in uniq}
            s["questions"] = [q for q in s["questions"] if id(q) in keep]
    report = validate(sections, questions, store, log)
    write_outputs(sections, questions, store)
    with open(os.path.join(OUT, "parse_report.txt"), "w", encoding="utf-8") as f:
        f.write(report)
    print(report)


if __name__ == "__main__":
    main()
