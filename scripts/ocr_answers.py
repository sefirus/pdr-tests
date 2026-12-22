#!/usr/bin/env python
"""OCR the scanned answer-key table (Numer_-vidpovidej-do-nakazu.pdf) into CSV.

Pipeline: PyMuPDF extract embedded page images -> background normalisation ->
deskew/deshear (Hough on line masks) -> horizontal/vertical line detection via
morphology -> grid cells -> per-cell Tesseract (digits whitelist) with
confidence -> question-number sequence checks -> CSV.

Output: source/answers_ocr.csv, flagged crops in out/ocr_debug/, log in
out/ocr_debug/ocr_log.txt.
"""
import csv
import os
import re
import sys
from multiprocessing import Pool

import cv2
import numpy as np
import pymupdf
import pytesseract

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF = os.path.join(HERE, "source", "answer-key-2025-10-29.pdf")
OUT_CSV = os.path.join(HERE, "source", "answers_ocr.csv")
DBG = os.path.join(HERE, "out", "ocr_debug")
ANS_CONF_MIN = 70

LOG = []


def log(msg):
    LOG.append(msg)
    print(msg, flush=True)


# ---------------------------------------------------------------- images
def page_images():
    doc = pymupdf.open(PDF)
    for i, page in enumerate(doc):
        imgs = page.get_images()
        assert len(imgs) == 1, (i, imgs)
        x = doc.extract_image(imgs[0][0])
        arr = cv2.imdecode(np.frombuffer(x["image"], np.uint8), cv2.IMREAD_GRAYSCALE)
        yield i + 1, arr


def normalise(g):
    """Divide by estimated background, then stretch so faint ink gets dark."""
    bg = cv2.medianBlur(g, 61).astype(np.float32)
    n = np.clip(g.astype(np.float32) / np.maximum(bg, 1) * 255, 0, 255)
    return n.astype(np.uint8)


def line_masks(n, thr):
    b = (n < thr).astype(np.uint8) * 255
    # bridge dashes only on faint pages (closing fuses text into bars otherwise)
    hb = cv2.morphologyEx(b, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (5 if thr > 210 else 1, 1)))
    h = cv2.morphologyEx(hb, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (45, 1)))
    # closing can fuse a line of text into a fat bar: drop anything >=7px thick
    thick = cv2.morphologyEx(h, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 7)))
    h = cv2.bitwise_and(h, cv2.bitwise_not(cv2.dilate(thick, np.ones((5, 15), np.uint8))))
    # remove horizontal lines first so right-aligned digit stacks can't be
    # chained into fake vertical lines through them
    bnoh = cv2.bitwise_and(b, cv2.bitwise_not(cv2.dilate(h, np.ones((5, 1), np.uint8))))
    vb = cv2.morphologyEx(bnoh, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 7)))
    v = cv2.morphologyEx(vb, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 22)))
    # restore continuity across the horizontal lines
    v = cv2.morphologyEx(v, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 15)))
    return b, h, v


def ink_threshold(n):
    """Faint pages need a looser threshold."""
    dark = np.percentile(n, 1.0)
    return 200 if dark < 120 else 228


def estimate_slopes(h, v):
    """Fit each long line (band around projection peak) with least squares;
    return median slope of horizontals (dy/dx) and verticals (dx/dy)."""
    def fit(mask, horiz):
        m = mask if horiz else mask.T
        prof = m.sum(1) / 255.0
        L = m.shape[1]
        sl = []
        for p, a, b in peaks(prof, 0.15 * L, merge=6):
            lo, hi = max(0, a - 10), min(m.shape[0], b + 11)
            ys, xs = np.nonzero(m[lo:hi])
            if len(xs) < 200 or xs.max() - xs.min() < 300:
                continue
            k = np.polyfit(xs.astype(float), ys.astype(float), 1)[0]
            sl.append(k)
        return float(np.median(sl)) if sl else 0.0, len(sl)
    (sh, nh), (sv, nv) = fit(h, True), fit(v, False)
    return sh, sv


def straighten(img, sh, sv, border):
    # y' = y - sh*x ; x' = x - sv*y   (inverse map approximated to first order)
    M = np.array([[1, -sv, 0], [-sh, 1, 0]], np.float32)
    return cv2.warpAffine(img, M, (img.shape[1], img.shape[0]), flags=cv2.INTER_CUBIC,
                          borderValue=border)


def peaks(profile, thr, merge=4):
    idx = np.where(profile > thr)[0]
    groups = []
    for i in idx:
        if groups and i - groups[-1][-1] <= merge:
            groups[-1].append(i)
        else:
            groups.append([i])
    return [(int(round(np.average(g, weights=profile[g]))), g[0], g[-1]) for g in groups]


# ---------------------------------------------------------------- OCR helpers
UP = 4          # cell upscaling factor
INK_K = 0.78    # ink threshold = lo + INK_K*(bg-lo) on the upscaled cell
INK_K_FAINT = 0.85


def clean_cell(n, linemask, x0, y0, x1, y1, inset=3, k=None):
    """Upscale cell UPx, contrast-normalise, binarise relative to the cell's own
    ink/background levels (so faint page-11 strokes survive), drop grid-line
    debris. Returns (clean gray image, ink pixel count, ink mask) at UP scale."""
    crop = n[y0 + inset:y1 - inset, x0 + inset:x1 - inset]
    big = cv2.resize(crop, None, fx=UP, fy=UP, interpolation=cv2.INTER_CUBIC).astype(np.float32)
    lo, bg = float(np.percentile(big, 0.5)), float(np.median(big))
    if bg - lo < 15:  # no real ink contrast -> blank
        z = np.zeros(big.shape, np.uint8)
        return np.full(big.shape, 255, np.uint8), 0, z
    b = (big < lo + (k or INK_K) * (bg - lo)).astype(np.uint8)
    num, lab, st, _ = cv2.connectedComponentsWithStats(b, 8)
    keep = np.zeros_like(b)
    H, W = b.shape
    for k in range(1, num):
        x, y, w, hh, a = st[k]
        if a < 40:
            continue
        # residual grid-line fragments hugging the crop border
        if w <= 4 * UP and hh > 0.5 * H and (x <= UP or x + w >= W - UP):
            continue
        if hh <= 4 * UP and w > 0.3 * W and (y <= UP or y + hh >= H - UP):
            continue
        if hh < 3 * UP and (y <= UP or y + hh >= H - UP):
            continue
        keep[lab == k] = 1
    if keep.sum() and np.ptp(np.nonzero(keep)[0]) < 7 * UP:
        keep[:] = 0
    clean = np.where(keep > 0, 0, 255).astype(np.uint8)
    return clean, int(keep.sum()), keep


def ocr_digits(img, psm, scale=1.0):
    im = img if scale == 1.0 else cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    im = cv2.GaussianBlur(im, (3, 3), 0)
    im = cv2.copyMakeBorder(im, 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255)
    cfg = f"--psm {psm} -c tessedit_char_whitelist=0123456789"
    d = pytesseract.image_to_data(im, config=cfg, output_type=pytesseract.Output.DICT)
    txt, confs = "", []
    for t, c in zip(d["text"], d["conf"]):
        t = t.strip()
        if t:
            txt += t
            confs.append(float(c))
    return txt, (min(confs) if confs else -1.0), im


def ocr_best(crop, psms, scales=(1.0, 0.75)):
    best = ("", -1.0, None)
    for s in scales:
        for p in psms:
            t, c, bw = ocr_digits(crop, p, s)
            if t and c > best[1]:
                best = (t, c, bw)
    return best


def ocr_job(args):
    """Cheap pass first; fall back to other psm/scale only when needed."""
    crop, kind = args
    if kind == "Q":
        order = [(7, 1.0), (8, 1.0), (7, 0.75), (13, 1.0)]
        ok = lambda t: t.isdigit() and 1 <= len(t) <= 3
    else:
        order = [(10, 1.0), (8, 1.0), (10, 0.75), (7, 1.0)]
        ok = lambda t: re.fullmatch(r"[1-5]", t) is not None
    best = ("", -1.0)
    for psm, sc in order:
        t, c, _ = ocr_digits(crop, psm, sc)
        if t and (ok(t), c) > (ok(best[0]), best[1]):
            best = (t, c)
        if ok(best[0]) and best[1] >= 85:
            break
    return best


def ink_bbox(keep):
    ys, xs = np.nonzero(keep)
    if len(xs) == 0:
        return None
    return xs.min(), ys.min(), xs.max(), ys.max()


# ---------------------------------------------------------------- page parse
def parse_page(pno, g):
    n0 = normalise(g)
    thr = ink_threshold(n0)
    _, h0, v0 = line_masks(n0, thr)
    sh, sv = estimate_slopes(h0, v0)
    n = straighten(n0, sh, sv, 255)
    ink, h, v = line_masks(n, thr)
    lines = cv2.bitwise_or(h, v)
    H, W = n.shape
    log(f"page {pno}: ink_thr={thr} slope_h={sh:.4f} shear_v={sv:.4f}")

    # vertical lines
    vprof = v.sum(0) / 255.0
    vx = [p for p, a, b in peaks(vprof, 250)]
    # the data block: rightmost 9 lines spaced ~70
    data_x = None
    for i in range(len(vx) - 8, -1, -1):
        cand = vx[i:i + 9]
        d = np.diff(cand)
        if len(cand) == 9 and d.min() > 55 and d.max() < 85:
            data_x = cand
            break
    assert data_x is not None, (pno, vx)
    # left edge of the row-label column: darkest ink column ~97px left of data block
    bprof = ink.sum(0) / 255.0
    lo_, hi_ = data_x[0] - 115, data_x[0] - 80
    rl_left = int(lo_ + np.argmax(bprof[lo_:hi_]))
    sec_right = rl_left
    log(f"  vlines={vx} data_x={data_x} rowlabel_left={rl_left}")

    # horizontal lines measured over data block
    hprof = h[:, data_x[0]:data_x[-1]].sum(1) / 255.0
    span = data_x[-1] - data_x[0]
    hy = [p for p, a, b in peaks(hprof, 0.35 * span)]
    # keep only those that form the table (rows 18..45 px)
    # longest contiguous chain of plausible rows (excludes title/footer text)
    runs, cur = [], []
    for a, b in zip(hy, hy[1:]):
        if 18 <= b - a <= 48:
            cur.append((a, b))
        else:
            if cur:
                runs.append(cur)
            cur = []
            log(f"  hline gap {a}-{b} ({b-a}px) breaks row chain")
    if cur:
        runs.append(cur)
    rows = max(runs, key=len)
    for r_ in runs:
        if r_ is not rows and len(r_) > 1:
            log(f"  WARN discarded row run {r_[0][0]}-{r_[-1][1]} ({len(r_)} rows)")
    # section boundaries: horizontal ink in label column at that y
    lab_x0 = max(0, sec_right - 115)

    def has_sec_line(y):
        band = h[max(0, y - 3):y + 4, lab_x0 + 8:sec_right - 8]
        return band.any(axis=0).mean() > 0.6

    # does the label column have a left border / exist on this page?
    out = []
    for r, (y0, y1) in enumerate(rows):
        # row-label cell
        crop, cnt, keep = clean_cell(n, None, rl_left, y0, data_x[0], y1)
        bb = ink_bbox(keep)
        lw = (bb[2] - bb[0] + 1) if bb else 0
        cells = []
        for c in range(8):
            cells.append((data_x[c], y0, data_x[c + 1], y1))
        out.append(dict(y0=y0, y1=y1, label_w=lw, cells=cells,
                        sec_top=has_sec_line(y0), sec_bot=has_sec_line(y1)))
    return n, lines, out, (lab_x0, sec_right), thr > 210


def section_label_ocr(n, x0, x1, y0, y1, tag):
    """OCR the number part of the merged 'Розділ N' cell (digits and '.')."""
    crop, cnt, keep = clean_cell(n, None, x0, y0, x1, y1, inset=4)
    if cnt < 30 * UP * UP:
        return ""
    # the label is one text line: restrict to the densest band of rows
    rows_ink = keep.sum(1)
    if rows_ink.max() == 0:
        return ""
    ys = np.nonzero(rows_ink > 0)[0]
    # split vertical ink into lines, take the biggest
    lines_, st_, pv = [], ys[0], ys[0]
    for y in ys[1:]:
        if y - pv > 3 * UP:
            lines_.append((st_, pv))
            st_ = y
        pv = y
    lines_.append((st_, pv))
    ly0, ly1 = max(lines_, key=lambda t: keep[t[0]:t[1] + 1].sum())
    band = keep[ly0:ly1 + 1]
    xs = np.nonzero(band.any(axis=0))[0]
    words, start, prev = [], xs[0], xs[0]
    for x in xs[1:]:
        if x - prev > 5 * UP:
            words.append((start, prev))
            start = x
        prev = x
    words.append((start, prev))
    if len(words) < 2:
        return ""
    a, b = words[-1]
    sub = crop[max(0, ly0 - 4 * UP):ly1 + 4 * UP, max(0, a - 3 * UP):b + 4 * UP]
    cv2.imwrite(os.path.join(DBG, f"label_{tag}.png"), sub)
    best = ("", -1.0)
    for psm in (7, 8, 13):
        im = cv2.copyMakeBorder(cv2.GaussianBlur(sub, (3, 3), 0), 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255)
        d = pytesseract.image_to_data(im, config=f"--psm {psm} -c tessedit_char_whitelist=0123456789.",
                                      output_type=pytesseract.Output.DICT)
        t = "".join(x.strip() for x in d["text"])
        cs = [float(c) for x, c in zip(d["text"], d["conf"]) if x.strip()]
        c = min(cs) if cs else -1
        if re.fullmatch(r"\d+(\.\d)?", t) and c > best[1]:
            best = (t, c)
    return best[0]


# ---------------------------------------------------------------- glyph templates
# Tesseract (digit whitelist) reliably drops the isolated serif "1" in this font
# (returns nothing or "|"). As a second, independent recogniser we build digit
# templates from this document's own glyphs (cells Tesseract read with high
# confidence and whose glyph count matches the string length), then classify
# every glyph by cosine similarity (k-NN). Final values reconcile both.
GW, GH = 20, 28


def glyph_boxes(keep):
    """Split ink mask into glyphs by x-overlap of connected components."""
    # close ~1 native px gaps so fragmented faint glyphs (page 11 "4") stay whole
    joined = cv2.morphologyEx(keep.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    num, lab, st, _ = cv2.connectedComponentsWithStats(joined, 8)
    comps = [tuple(st[k][:4]) for k in range(1, num) if st[k][4] >= 40]
    comps.sort()
    groups = []
    for x, y, w, h in comps:
        if groups and x <= groups[-1][1] - 1:
            g = groups[-1]
            groups[-1] = [g[0], max(g[1], x + w), min(g[2], y), max(g[3], y + h)]
        else:
            groups.append([x, x + w, y, y + h])
    if not groups:
        return []
    hmax = max(g[3] - g[2] for g in groups)
    return [g for g in groups if g[3] - g[2] >= 0.45 * hmax]


def glyph_feat(keep, box):
    x0, x1, y0, y1 = box
    g = keep[y0:y1, x0:x1].astype(np.float32)
    h, w = g.shape
    sc = (GH - 2) / max(h, 1)
    nw = max(1, min(GW, int(round(w * sc))))
    r = cv2.resize(g, (nw, GH - 2), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((GH, GW), np.float32)
    ox = (GW - nw) // 2
    canvas[1:GH - 1, ox:ox + nw] = r
    canvas = cv2.GaussianBlur(canvas, (3, 3), 0)
    v = canvas.ravel()
    v = v - v.mean()
    return v / (np.linalg.norm(v) + 1e-6), w / max(h, 1)


class Templates:
    def __init__(self):
        self.X, self.y = [], []

    def add(self, f, d):
        self.X.append(f)
        self.y.append(d)

    def finish(self):
        self.X = np.array(self.X)
        self.y = np.array(self.y)

    def classify(self, f, k=5):
        sims = self.X @ f
        best = {}
        for d in set(self.y.tolist()):
            sd = np.sort(sims[self.y == d])[::-1][:k]
            best[d] = float(sd.mean())
        order = sorted(best.items(), key=lambda kv: -kv[1])
        (d1, s1), (d2, s2) = order[0], order[1]
        return d1, s1, s1 - s2


def tmpl_read(T, keep):
    """Return (string, min_sim, min_margin) for all glyphs in the cell."""
    boxes = glyph_boxes(keep)
    if not boxes:
        return "", 0.0, 0.0
    out, sims, mars = "", [], []
    for b in boxes:
        f, _ = glyph_feat(keep, b)
        d, s, m = T.classify(f)
        out += d
        sims.append(s)
        mars.append(m)
    return out, min(sims), min(mars)


TM_SIM_OK, TM_MARGIN_OK = 0.80, 0.08


# ---------------------------------------------------------------- main
def main():
    os.makedirs(DBG, exist_ok=True)
    for f in os.listdir(DBG):
        if f.endswith(".png") or f.endswith(".txt"):
            os.remove(os.path.join(DBG, f))

    allrows = []  # (page, row_index, rowinfo, n, lines, labcol)
    pages = {}
    for pno, g in page_images():
        n, lines, rows, labcol, faint = parse_page(pno, g)
        pages[pno] = (n, lines, labcol, faint)
        if faint:
            log(f"  page {pno} is faint: using ink k={INK_K_FAINT}")
        for i, r in enumerate(rows):
            allrows.append((pno, i, r))
        log(f"  rows={len(rows)}")

    # row type by label ink width: 2-means
    ws = np.array([r["label_w"] for _, _, r in allrows], float)
    c1, c2 = np.percentile(ws, 20), np.percentile(ws, 80)
    for _ in range(20):
        a = np.abs(ws - c1) < np.abs(ws - c2)
        c1, c2 = ws[a].mean(), ws[~a].mean()
    cut = (c1 + c2) / 2
    log(f"row-label width clusters {c1:.1f} / {c2:.1f} cut {cut:.1f} (narrow=Питання, wide=Відповідь)")
    wtypes = ["Q" if w < cut else "A" for w in ws]
    # rows strictly alternate Питання/Відповідь through the whole document
    # (page breaks included); pick the phase that agrees with most width votes
    ph = [sum((wtypes[k] == "Q") == (k % 2 == p) for k in range(len(wtypes))) for p in (0, 1)]
    phase = 0 if ph[0] >= ph[1] else 1
    types = ["Q" if k % 2 == phase else "A" for k in range(len(wtypes))]
    log(f"row-type alternation agrees with width vote on {max(ph)}/{len(wtypes)} rows")
    for k in range(len(types)):
        if types[k] != wtypes[k]:
            log(f"  note: width vote disagrees with alternation at p{allrows[k][0]} r{allrows[k][1]} (w={ws[k]:.0f}) -> {types[k]}")

    # section label spans per page: consecutive rows between section lines
    sec_label_for = {}
    for pno, (n, lines, (lx0, lx1), faint) in pages.items():
        prow = [(i, r) for (p, i, r) in allrows if p == pno]
        start = 0
        for k, (i, r) in enumerate(prow):
            last = k == len(prow) - 1
            if r["sec_bot"] or last:
                y0, y1 = prow[start][1]["y0"], r["y1"]
                lbl = section_label_ocr(n, lx0, lx1, y0, y1, f"p{pno}_r{prow[start][0]}")
                for kk in range(start, k + 1):
                    sec_label_for[(pno, prow[kk][0])] = (lbl, prow[start][0])
                start = k + 1

    # OCR every data cell (parallel)
    ocr = {}
    jobs = []
    for idx, (pno, i, r) in enumerate(allrows):
        n, lines, _, faint = pages[pno]
        for c, (x0, y0, x1, y1) in enumerate(r["cells"]):
            crop, cnt, keep = clean_cell(n, None, x0, y0, x1, y1, k=INK_K_FAINT if faint else None)
            if cnt < 15 * UP * UP:
                ocr[(pno, i, c)] = ("", 100.0, crop, True, "", 100.0, "", 1.0, 1.0, "blank")
                continue
            jobs.append(((pno, i, c), crop, keep, types[idx]))
    log(f"OCR {len(jobs)} non-blank cells")
    with Pool(max(1, (os.cpu_count() or 2) - 1)) as pool:
        res = pool.map(ocr_job, [(crop, kind) for _, crop, _, kind in jobs], chunksize=16)
    tess = {}
    for (key, crop, keep, kind), (t, conf) in zip(jobs, res):
        tess[key] = (t, conf)

    # build glyph templates from confident Tesseract reads
    T = Templates()
    for (key, crop, keep, kind) in jobs:
        t, conf = tess[key]
        if conf >= 90 and t.isdigit():
            boxes = glyph_boxes(keep)
            if len(boxes) == len(t):
                for b, d in zip(boxes, t):
                    T.add(glyph_feat(keep, b)[0], d)
    T.finish()
    log("template samples per digit: " + ", ".join(f"{d}:{int((T.y == d).sum())}" for d in "0123456789"))

    # reconcile Tesseract and template reads
    stats = {}
    for (key, crop, keep, kind) in jobs:
        t, conf = tess[key]
        m, sim, mar = tmpl_read(T, keep)
        tm_ok = sim >= TM_SIM_OK and mar >= TM_MARGIN_OK
        if t == m:
            val, vconf, how = t, max(conf, sim * 100), "agree"
        elif t == "" and tm_ok:
            val, vconf, how = m, sim * 100 * 0.9, "tmpl_only"
        elif t.isdigit() and m.isdigit() and len(t) != len(m) and tm_ok and set(t) <= set(m) and "1" in m:
            # tesseract dropped a "1" inside a multi-digit number (e.g. '7' for '17')
            val, vconf, how = m, sim * 100 * 0.9, "tmpl_fill1"
        else:
            val, vconf, how = t, min(conf, sim * 100), "disagree"
        stats[how] = stats.get(how, 0) + 1
        ocr[key] = (val, vconf, crop, False, t, conf, m, sim, mar, how)
    log("reconcile: " + str(stats))

    # pair Q rows with following A rows
    rows_out = []
    prev_q = 0
    ordinal = 0
    corrections = 0
    pairs = []
    k = 0
    while k < len(allrows):
        if types[k] == "Q" and k + 1 < len(allrows) and types[k + 1] == "A":
            pairs.append((k, k + 1))
            k += 2
        else:
            log(f"  WARN unpaired row p{allrows[k][0]} r{allrows[k][1]} type {types[k]}")
            k += 1
    # flatten question cells in reading order for lookahead
    qseq = []
    for qk, ak in pairs:
        pq, iq, _ = allrows[qk]
        pa, ia, _ = allrows[ak]
        for c in range(8):
            qt, qc, qcrop, qblank = ocr[(pq, iq, c)][:4]
            qseq.append((qk, ak, c, qt, qc, qblank))

    nonblank = [j for j, s in enumerate(qseq) if not s[5]]
    nb_next = {nonblank[t]: nonblank[t + 1] for t in range(len(nonblank) - 1)}

    def val(j):
        t = qseq[j][3]
        return int(t) if t.isdigit() else None

    last_label = None
    for j, (qk, ak, c, qt, qc, qblank) in enumerate(qseq):
        pq, iq, rq = allrows[qk]
        pa, ia, ra = allrows[ak]
        at, aconf, acrop, ablank, a_t, a_tc, a_m, a_s, a_mar, a_how = ocr[(pa, ia, c)]
        flags = []
        if qblank:
            if not ablank:
                flags.append("q_blank_answer_present")
                q = ""
            else:
                continue  # blank pair
        else:
            v = val(j)
            cont = prev_q + 1
            nxt = val(nb_next[j]) if j in nb_next else None
            full = ocr[(pq, iq, c)]
            cands = {x for x in (full[0], full[4], full[6]) if x.isdigit()}
            cands = {int(x) for x in cands}
            # Numbers inside a section are consecutive; the only allowed jump is
            # a restart at 1, which always begins a new row (first non-blank cell;
            # section 53 starts with a blank column-0 cell).
            row_first = min(cc for cc in range(8) if not ocr[(pq, iq, cc)][3])
            if c != row_first:
                restart = False
            elif cont in cands:
                restart = 1 in cands and nxt == 2
            else:
                restart = (1 in cands and nxt != cont + 1) or nxt == 2
            if restart:
                q = 1
            elif cont in cands:
                q = cont
            else:
                q = cont
                if not (nxt is not None and nxt == cont + 1):
                    flags.append("qnum_guess")
            if q != v:
                if q in cands:
                    log(f"  qnum resolved by 2nd engine p{pq} r{iq} c{c}: tess='{full[4]}' tmpl='{full[6]}' -> {q}")
                else:
                    flags.append("qnum_corrected")
                    corrections += 1
                    log(f"  qnum correction p{pq} r{iq} c{c}: ocr='{qt}' (tess='{full[4]}' tmpl='{full[6]}') conf={qc:.0f} -> {q}")
            if q == 1:
                ordinal += 1
            prev_q = q
            if qc < 60 and "qnum_corrected" not in flags:
                log(f"  note low-conf qnum p{pq} r{iq} c{c}: '{qt}' conf={qc:.0f} (accepted by sequence)")
        lbl, _ = sec_label_for.get((pq, iq), ("", None))
        # answer validation
        if ablank:
            flags.append("blank")
            ans = ""
        else:
            ans = at
            if not re.fullmatch(r"[1-5]", at):
                flags.append("not_digit" if not re.fullmatch(r"\d", at or "x") else "out_of_range")
            if a_how == "disagree":
                flags.append(f"engines_disagree(tess={a_t or '-'},tmpl={a_m or '-'})")
            if aconf < ANS_CONF_MIN:
                flags.append("low_conf")
        flag = ";".join(flags)
        aflag = [f for f in flags if f.split("(")[0] in ("blank", "not_digit", "out_of_range", "low_conf", "q_blank_answer_present", "engines_disagree")]
        if aflag:
            cv2.imwrite(os.path.join(DBG, f"p{pa}_r{ia}_c{c}.png"), acrop)
        rows_out.append(dict(page=pa, row_index=ia, section_ordinal=ordinal,
                             section_label_ocr=lbl, question=q, answer=ans,
                             answer_conf=f"{aconf:.0f}", flag=flag))

    with open(OUT_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["page", "row_index", "section_ordinal", "section_label_ocr",
                                          "question", "answer", "answer_conf", "flag"])
        w.writeheader()
        w.writerows(rows_out)
    log(f"wrote {len(rows_out)} rows, {corrections} qnum corrections")
    with open(os.path.join(DBG, "ocr_log.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(LOG) + "\n")


if __name__ == "__main__":
    main()
