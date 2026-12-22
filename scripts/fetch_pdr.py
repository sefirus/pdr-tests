#!/usr/bin/env python3
"""One-off developer step: download the official text of Правила дорожнього руху
(Постанова КМУ №1306 від 10.10.2001) from zakon.rada.gov.ua into source/pdr/.

NOT run in CI. Afterwards run scripts/build_rules.py (offline) to regenerate
app/public/data/rules.json.

Saves:
  source/pdr/pdr_print.html      - print view of the full current edition
  source/pdr/annex1_signs.docx   - Додаток 1 (sign pictures; text of the signs is
                                   in chapter 33 of the HTML itself)
  source/pdr/SOURCE.md           - provenance (URL, fetch date, edition)

Uses only the standard library.
"""
import datetime
import html
import pathlib
import re
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "source" / "pdr"
URL = "https://zakon.rada.gov.ua/laws/show/1306-2001-%D0%BF/print"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "uk,en;q=0.5",
    })
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    time.sleep(2)  # be polite
    return data


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    raw = get(URL)
    text = raw.decode("utf-8")
    if "33. ДОРОЖНІ ЗНАКИ" not in text:
        raise SystemExit("Unexpected page content (blocked?)")
    (OUT / "pdr_print.html").write_bytes(raw)

    m = re.search(r'href="([^"]+\.docx?)">33\. ДОРОЖНІ ЗНАКИ</a>', text)
    annex_url = m.group(1) if m else None
    if annex_url:
        (OUT / "annex1_signs.docx").write_bytes(get(annex_url))

    plain = html.unescape(re.sub(r"<[^>]+>", " ", text))
    plain = re.sub(r"\s+", " ", plain)
    ed = re.search(r"Редакція\s+від\s+(\d\d\.\d\d\.\d{4})\s*,\s*підстава\s*[—-]\s*(\S+)", plain)
    edition = f"редакція від {ed.group(1)} (підстава — {ed.group(2)})" if ed else "unknown"
    fetched = datetime.date.today().isoformat()

    (OUT / "SOURCE.md").write_text(f"""# Source of the ПДР text

- Document: Правила дорожнього руху, затверджені постановою КМУ від 10.10.2001 № 1306
- Publisher: Верховна Рада України, База даних «Законодавство України» (official)
- Text URL (print view): {URL}
- Annex 1 (sign pictures, DOCX): {annex_url or 'n/a'}
- Edition shown by source: {edition}
- Fetched: {fetched}

Files:
- `pdr_print.html` – raw HTML of the print view (full text, chapters 1–34 and annex links).
- `annex1_signs.docx` – Додаток 1 «Дорожні знаки» (tables of sign pictures + numbers).

Chapter 33/34 texts (sign and marking descriptions) are part of the HTML.
Додаток 2 (markings) contains only composite drawings without per-marking
labels, so it is not downloaded. Regenerate with `scripts/fetch_pdr.py`, then
`scripts/build_rules.py`.
""", encoding="utf-8")
    print("edition:", edition)
    print("annex:", annex_url)
    print("saved to", OUT)


if __name__ == "__main__":
    main()
