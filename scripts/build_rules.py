#!/usr/bin/env python3
"""Build app/public/data/rules.json (+ rules-img/*.webp) from source/pdr/.

Offline: parses the raw files saved by scripts/fetch_pdr.py. Safe for CI.

Output contract:
{
  "source": url, "edition": str, "fetched": "YYYY-MM-DD",
  "chapters": [{"n": 1, "title": "...", "clauses": [{"id": "1.1", "html": "..."}, ...]}, ...]
}
- Chapter 1 definitions: one clause per term, id "1.10:<term>", plus "term".
- Chapters 33/34: clauses are signs / markings (id = number(s) as printed, e.g.
  "1.4.1-1.4.7"), with "kind": "sign" | "marking". Each group heading
  ("1. Попереджувальні знаки") is a clause with id "1", "2", ... carrying the
  group title and any introductory text. Sign clauses also have "signs": the
  list of individual sign numbers covered.
- Superscript clause numbers (8.2 with superscript 1) get id "8.2-1"; the html
  shows "8.2¹".
"""
from __future__ import annotations

import html as htmlmod
import io
import json
import pathlib
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup, NavigableString, Tag
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "source" / "pdr"
OUT_JSON = ROOT / "app" / "public" / "data" / "rules.json"
OUT_IMG = ROOT / "app" / "public" / "data" / "rules-img"
IMG_MAX = 160

SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
CH_HEAD = re.compile(r"^(\d{1,2})\.\s+([А-ЯІЇЄҐ’'ʼ ,\-*]+)$")
NUM = r"\d+\.\d+(?:\.\d+)*"
INLINE_NUM = r"\d\.\d{1,2}(?:\.\d)?"  # sign numbers glued together in picture cells
# obvious misprints in the annex 1 tables
SIGN_FIXUPS = {"5.81.3": "5.81"}
# a cell that holds the pictures of several signs under one number
SIGN_VARIANT_SPLIT = {"5.79.1": ["5.79.1", "5.79.2"]}
SIGN_LABEL = re.compile(rf"^({NUM}(?:\s*(?:-|–|,|і)\s*{NUM})*)(?=[\s“\"«(.]|$)")


def esc(s: str) -> str:
    return htmlmod.escape(s, quote=False)


def norm_ws(s: str) -> str:
    return re.sub(r"[ \t\r\n ]+", " ", s).strip()


# ---------------------------------------------------------------- HTML text
def inline_html(node: Tag) -> str:
    """Render a <p>/<td> content to minimal safe inline html."""
    out: list[str] = []

    def walk(n):
        if isinstance(n, NavigableString):
            out.append(esc(str(n)))
            return
        if not isinstance(n, Tag):
            return
        name = n.name
        if name == "br":
            out.append("<br>")
            return
        if name == "img":
            return
        cls = n.get("class") or []
        if name == "span" and "rvts37" in cls:
            # superscript: zakon.rada inserts a hidden "-" (font-size:0) before it
            txt = "".join(
                c.get_text() for c in n.children
                if not (isinstance(c, Tag) and "font-size:0" in (c.get("style") or "").replace(" ", ""))
            ) if any(isinstance(c, Tag) for c in n.children) else n.get_text()
            txt = txt.strip()
            out.append(esc(txt.translate(SUP)) if txt.isdigit() else esc(txt))
            return
        for c in n.children:
            walk(c)

    walk(node)
    s = "".join(out)
    s = re.sub(r"[ \t\r\n ]+", " ", s)
    s = re.sub(r"\s*<br>\s*", "<br>", s)
    s = re.sub(r"^(<br>)+|(<br>)+$", "", s.strip())
    return s.strip()


def plain(node: Tag) -> str:
    """Text as zakon renders for copy (hidden '-' before superscripts kept)."""
    return norm_ws(node.get_text())


def is_note(text: str) -> bool:
    t = text.strip()
    return t.startswith("{") and t.endswith("}")


def table_html(tbl: Tag) -> str:
    rows = []
    for tr in tbl.find_all("tr"):
        cells = tr.find_all("td", recursive=False) or tr.find_all("td")
        rows.append(cells)
    if not rows:
        return ""
    first = norm_ws(rows[0][0].get_text(" ")) if rows[0] else ""
    if first.startswith("___"):
        # footnote / remark table: "__________ Примітки:" | paragraphs
        parts = []
        for cells in rows:
            if not cells:
                continue
            label = norm_ws(cells[0].get_text(" ")).lstrip("_ ").strip()
            if label:
                parts.append(f"<p><i>{esc(label)}</i></p>")
            for c in cells[1:]:
                ps = c.find_all("p") or [c]
                for p in ps:
                    h = inline_html(p)
                    if h and not is_note(p.get_text()):
                        parts.append(f"<p>{h}</p>")
        return "".join(parts)
    items = []
    for i, cells in enumerate(rows):
        vals = [inline_html(c) for c in cells]
        vals = [v for v in vals if v]
        if not vals:
            continue
        li = " — ".join(vals)
        if i == 0:
            li = f"<b>{li}</b>"
        items.append(f"<li>{li}</li>")
    return f"<ul>{''.join(items)}</ul>" if items else ""


# ----------------------------------------------------------- annex 1 images
def sign_key(num: str) -> tuple:
    return tuple(int(x) for x in num.split("."))


def load_sign_images() -> dict[str, bytes]:
    """Return {sign number: image bytes} from the annex 1 docx tables."""
    path = SRC / "annex1_signs.docx"
    if not path.exists():
        return {}
    z = zipfile.ZipFile(path)
    rels = z.read("word/_rels/document.xml.rels").decode()
    rid2file = dict(re.findall(r'Id="(rId\d+)"[^>]*?Target="([^"]+)"', rels))
    rid2file.update({a: b for b, a in re.findall(r'Target="([^"]+)"[^>]*?Id="(rId\d+)"', rels)})
    root = ET.fromstring(z.read("word/document.xml"))
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

    def cells_of(tr):
        res, col = [], 0
        for tc in tr.findall(W + "tc"):
            span = tc.find(f"{W}tcPr/{W}gridSpan")
            w = int(span.get(W + "val", 1)) if span is not None else 1
            rids = [e.get(R + "embed") for e in tc.iter() if e.get(R + "embed")]
            rids += [e.get(R + "id") for e in tc.iter() if e.tag.endswith("imagedata") and e.get(R + "id")]
            text = norm_ws("".join(t.text or "" for t in tc.iter(W + "t"))).replace("..", ".")
            res.append((col, rids, text))
            col += w
        return res

    def media(rid):
        target = rid2file.get(rid)
        if not target:
            return None
        return z.read("word/" + target.lstrip("/").removeprefix("word/"))

    # Layout: a row of picture cells followed by a row with the sign numbers in
    # the same grid columns (sometimes a few rows further down when cells are
    # merged vertically); some cells hold several pictures with numbers inline.
    pairs: list[tuple[str, str]] = []  # (number, rId) in document order
    for tbl in root.iter(W + "tbl"):
        parsed = [cells_of(tr) for tr in tbl.findall(W + "tr")]
        for i, row in enumerate(parsed):
            for col, rids, text in row:
                if not rids:
                    continue
                inline = re.findall(INLINE_NUM, text)
                if inline:
                    if len(inline) == len(rids):
                        pairs += list(zip(inline, rids))
                    elif len(inline) == 1:
                        pairs += [(inline[0], r) for r in rids]
                    continue
                idx = row.index((col, rids, text))
                for below in parsed[i + 1:i + 4]:
                    # the grid spans in this document are sloppy: if both rows
                    # have the same number of cells, pair by cell index
                    if len(below) == len(row):
                        cell = below[idx]
                    else:
                        cell = next((c for c in below if c[0] == col), None)
                    if cell is None:
                        continue
                    if cell[1] and not re.fullmatch(NUM, cell[2]):
                        break  # another picture row
                    if re.fullmatch(NUM, cell[2]):
                        pairs += [(cell[2], r) for r in rids]
                        break

    # a picture paragraph outside the tables followed by its number ("7.30")
    body = list(root.find(W + "body"))
    for el, nxt in zip(body, body[1:]):
        if el.tag != W + "p" or nxt.tag != W + "p":
            continue
        rids = [e.get(R + "embed") for e in el.iter() if e.get(R + "embed")]
        label = norm_ws("".join(t.text or "" for t in nxt.iter(W + "t")))
        if len(rids) == 1 and re.fullmatch(NUM, label):
            pairs.append((label, rids[0]))

    result: dict[str, list[bytes]] = {}
    prev = None
    for num, rid in pairs:
        num = SIGN_FIXUPS.get(num, num)
        # fix a truncated number in the source table ("1.3" printed instead of "1.35")
        if prev and sign_key(num) < sign_key(prev):
            parts = prev.split(".")
            parts[-1] = str(int(parts[-1]) + 1)
            cand = ".".join(parts)
            if cand.startswith(num):
                print(f"annex1: sign number {num!r} after {prev} read as {cand}")
                num = cand
        prev = num
        data = media(rid)
        if data and data not in result.setdefault(num, []):
            result[num].append(data)
    for num, targets in SIGN_VARIANT_SPLIT.items():
        variants = result.pop(num, [])
        if len(variants) == len(targets):
            for t, v in zip(targets, variants):
                result.setdefault(t, []).append(v)
        else:
            result[num] = variants
    return result


def save_webp(name: str, data: bytes) -> str | None:
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    im = im.convert("RGBA")
    # trim fully white / transparent borders
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    flat = Image.alpha_composite(bg, im).convert("RGB")
    inv = Image.eval(flat, lambda v: 255 - v)
    bbox = inv.point(lambda v: 255 if v > 12 else 0).getbbox()
    if bbox:
        im = im.crop(bbox)
    im.thumbnail((IMG_MAX, IMG_MAX), Image.LANCZOS)
    im.save(OUT_IMG / name, "WEBP", quality=80, method=6)
    return name


# ------------------------------------------------------------------ parsing
def chapter_title(raw: str) -> str:
    t = raw.strip().rstrip("*").strip().lower()
    return t[:1].upper() + t[1:]


def clause_key(cid: str) -> tuple:
    head = re.split(r"[:\s,–]", cid)[0]
    head = re.split(r"(?<=\d)-(?=\d+\.)", head)[0]  # range "1.4.1-1.4.7"
    m = re.match(r"^(\d+(?:\.\d+)*)(?:-(\d+))?", head)
    base = tuple(int(x) for x in m.group(1).split("."))
    # superscript clauses (8.5-1) come after the sub-items 8.5.1, 8.5.2 …
    return base + ((1000 + int(m.group(2)),) if m.group(2) else ())


def parse_label(label: str) -> list[tuple[str, str]]:
    """'1.3.1, 1.3.2' -> [(1.3.1,1.3.1),(1.3.2,1.3.2)]; '1.4.1-1.4.7' -> [(1.4.1,1.4.7)]"""
    spans = []
    for part in re.split(r"\s*(?:,|і)\s*", label):
        part = part.strip()
        m = re.fullmatch(rf"({NUM})\s*[-–]\s*({NUM})", part)
        if m:
            spans.append(m.groups())
        elif part:
            spans.append((part, part))
    return spans


def covers(spans: list[tuple[str, str]], num: str) -> bool:
    k = sign_key(num)
    return any(sign_key(a) <= k <= sign_key(b) for a, b in spans)


def expand_label(spans: list[tuple[str, str]], order: list[str]) -> list[str]:
    nums: list[str] = []
    for a, b in spans:
        inside = [n for n in order if sign_key(a) <= sign_key(n) <= sign_key(b)]
        nums += inside if (inside and a != b) else ([a] if a == b else [a, b])
    return list(dict.fromkeys(nums))


def main() -> int:
    raw = (SRC / "pdr_print.html").read_text(encoding="utf-8")
    meta = (SRC / "SOURCE.md").read_text(encoding="utf-8")
    url = re.search(r"Text URL \(print view\): (\S+)", meta).group(1).removesuffix("/print")
    edition = re.search(r"Edition shown by source: (.+)", meta).group(1).strip()
    fetched = re.search(r"Fetched: (\d{4}-\d\d-\d\d)", meta).group(1)

    soup = BeautifulSoup(raw, "html.parser")
    article = soup.find(id="article")

    # blocks in document order: top-level <p> (not inside a table) and <table>
    blocks: list[Tag] = []
    for el in article.find_all(["p", "table"]):
        if el.find_parent("table") is not None:
            continue
        blocks.append(el)

    # body = from "ПРАВИЛА ДОРОЖНЬОГО РУХУ" up to the first annex
    start = next(i for i, b in enumerate(blocks)
                 if b.name == "p" and plain(b) == "ПРАВИЛА ДОРОЖНЬОГО РУХУ")
    end = next(i for i, b in enumerate(blocks)
               if i > start and b.name == "table" and plain(b).startswith("Додаток 1"))
    body = blocks[start + 1:end]

    sign_imgs = load_sign_images()
    sign_order = sorted(sign_imgs, key=sign_key)
    OUT_IMG.mkdir(parents=True, exist_ok=True)
    for f in OUT_IMG.glob("sign-*.webp"):
        f.unlink()
    img_files: dict[str, list[str]] = {}
    for num, variants in sign_imgs.items():
        for k, data in enumerate(variants):
            stem = "sign-" + num.replace(".", "_") + (f"-{k + 1}" if k else "")
            name = save_webp(stem + ".webp", data)
            if name:
                img_files.setdefault(num, []).append(name)

    chapters: list[dict] = []
    ch = None
    cur = None        # current clause dict
    cur_parts = None  # list of html fragments
    cur_spans: list[tuple[str, str]] = []
    group = None
    pending: list[str] = []  # content before the first clause of a chapter

    def flush():
        nonlocal cur, cur_parts
        if cur is not None:
            # chapter-level footnotes printed before the first clause go at its end
            cur["html"] = "".join(cur_parts + cur.pop("_tail", []))
            ch["clauses"].append(cur)
        cur, cur_parts = None, None

    def new_clause(cid: str, extra: dict | None = None):
        nonlocal cur, cur_parts, pending
        flush()
        cur = {"id": cid}
        if extra:
            cur.update(extra)
        cur_parts = []
        if pending:
            cur["_tail"] = pending
            pending = []

    for b in body:
        if b.name == "table":
            h = table_html(b)
            if h:
                (cur_parts if cur is not None else pending).append(h)
            continue
        text = plain(b)
        if not text or is_note(text):
            continue
        cls = " ".join(b.get("class") or [])
        m = CH_HEAD.match(text)
        if cls.startswith("rvps7") and m:
            flush()
            ch = {"n": int(m.group(1)), "title": chapter_title(m.group(2)), "clauses": []}
            chapters.append(ch)
            group, pending = None, []
            continue
        if ch is None:
            continue
        h = inline_html(b)
        para = f"<p>{h}</p>"
        if h.startswith("___"):  # footnote: "__________<br>* text"
            para = "<p><i>" + re.sub(r"^_+(<br>)?\s*", "", h) + "</i></p>"
        kind = {33: "sign", 34: "marking"}.get(ch["n"])

        if kind:
            gm = re.match(r"^(\d+)\.\s+(\S.*)$", text)
            if cls.startswith("rvps12") and gm:
                group = gm.group(1)
                new_clause(group, {"kind": kind})
                cur_parts.append(f"<p><b>{esc(text)}</b></p>")
                cur_spans = []
                continue
            lm = SIGN_LABEL.match(text)
            if lm and group and lm.group(1).split(".")[0] == group:
                label = norm_ws(lm.group(1))
                spans = parse_label(label)
                nums = expand_label(spans, sign_order if kind == "sign" else [])
                # "5.59 “Покажчик напрямку” і 5.60 “Покажчик напрямків”."
                for extra in re.findall(rf"”\s*(?:,|і)\s+({NUM})\s+“", text.split(".”")[0] + "”"):
                    if extra.split(".")[0] == group:
                        nums.append(extra)
                        spans = spans + [(extra, extra)]
                first = spans[0][0]
                if cur is None or cur["id"] == group or (
                        sign_key(first) > sign_key(parse_label(cur["id"])[0][0])
                        and not covers(cur_spans, first)):
                    new_clause(label, {"kind": kind})
                    if kind == "sign":
                        cur["signs"] = nums
                        imgs = [f'<img src="rules-img/{f}" alt="{n}">'
                                for n in nums for f in img_files.get(n, [])]
                        if imgs:
                            cur_parts.append("<p>" + "".join(imgs) + "</p>")
                    cur_spans = spans
            (cur_parts if cur is not None else pending).append(para)
            continue

        cm = re.match(r"^(\d+)\.(\d+(?:\.\d+)*)(?:-(\d+))?\.?\s", text)
        cid = cm and f"{cm.group(1)}.{cm.group(2)}" + (f"-{cm.group(3)}" if cm.group(3) else "")
        if (cm and int(cm.group(1)) == ch["n"] and cls.startswith("rvps2")
                and (cur is None or clause_key(cid) > clause_key(cur["id"]))):
            new_clause(cid)
            cur_parts.append(para)
            continue

        # chapter 1, clause 1.10: one clause per defined term
        if cur is not None and cur["id"].startswith("1.10"):
            tm = re.match(r"^([a-zа-яіїєґ’'ʼ][^–—]{0,90}?)\s+[-–—]\s+\S", text)
            if tm and cls.startswith("rvps2"):
                term = norm_ws(tm.group(1)).lower()
                flush()
                cur = {"id": f"1.10:{term}", "term": term}
                cur_parts = [f"<p><b>{esc(term)}</b>{h[len(tm.group(1)):] if h.lower().startswith(term) else ' — ' + h}</p>"]
                continue
        (cur_parts if cur is not None else pending).append(para)

    flush()

    # ------------------------------------------------------------ validate
    ok = True
    ns = [c["n"] for c in chapters]
    if ns != list(range(1, 35)):
        print("ERROR chapter numbers:", ns)
        ok = False
    allowed = re.compile(r"</?(p|ul|ol|li|b|i|br)>|<img src=\"rules-img/[^\"]+\" alt=\"[^\"]*\">")
    for c in chapters:
        ids = [x["id"] for x in c["clauses"]]
        if not ids:
            print("ERROR empty chapter", c["n"]); ok = False
        if len(ids) != len(set(ids)):
            dup = {i for i in ids if ids.count(i) > 1}
            print("ERROR duplicate ids in", c["n"], dup); ok = False
        keys = [clause_key(i) for i in ids]
        for a, b2, ia, ib in zip(keys, keys[1:], ids, ids[1:]):
            if b2 < a or (b2 == a and not ib.startswith("1.10:")):
                print(f"ERROR non-increasing ids in ch {c['n']}: {ia} -> {ib}"); ok = False
        for x in c["clauses"]:
            leftover = allowed.sub("", x["html"])
            if "<" in leftover or ">" in leftover:
                print("ERROR disallowed markup in", x["id"], leftover[:120]); ok = False
            if "{" in x["html"]:
                print("WARN brace in", x["id"])
        print(f"{c['n']:>2} {len(ids):>4}  {c['title']}")

    data = {"source": url, "edition": edition, "fetched": fetched, "chapters": chapters}
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    total = sum(len(c["clauses"]) for c in chapters)
    img_bytes = sum(f.stat().st_size for f in OUT_IMG.glob("*.webp"))
    print(f"clauses: {total}; rules.json {OUT_JSON.stat().st_size/1024:.0f} KB; "
          f"signs with images: {len(img_files)}, files: {sum(map(len, img_files.values()))} ({img_bytes/1024:.0f} KB)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
