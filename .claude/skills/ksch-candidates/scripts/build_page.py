#!/usr/bin/env python3
"""Step 5: merge the agents' answers, cut the scan snippets and build the review page(s).

Usage: build_page.py <work_dir> <scans_dir> [--out <dir>] [--max-lines 5] [--per-page 200]
                     [--title "..."] [--exclude LEMMA ...]

- reads <work_dir>/short.json and <work_dir>/res_*.json (agent answers),
- keeps articles with found=true and lines <= --max-lines, drops notes that say the entry is longer /
  continues, drops duplicates (same printed text found twice), drops --exclude lemmas,
- writes <work_dir>/ok_final.json (the list apply_flags.py uses) and, in <out> (default <work_dir>/page),
  index.html (+ img/NN.jpg), or part1/, part2/ ... with --per-page cards each (publish limit 256 files),
- the page lists the articles grouped by issue (band) in issue order, one card per article with a
  scan snippet (red bar = the article), author, free-from year, printed lines, correction state.
"""
import argparse
import glob
import html
import os
import re
import urllib.parse

from PIL import Image, ImageDraw

from ksch_common import XR, band_block, load, save

BAD_NOTES = ("continues", "longer", "Nachtrag article", "runs over")
CSS = """:root{--bg:#f6f4ef;--fg:#1d1d1b;--mut:#6b675f;--card:#fff;--line:#ddd8cc;--acc:#8a2a1f}
@media(prefers-color-scheme:dark){:root{--bg:#191917;--fg:#ecebe6;--mut:#a09b90;--card:#232321;--line:#3a3935;--acc:#e08c7e}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}
header{max-width:1100px;margin:0 auto;padding:32px 20px 8px}
h1{margin:0 0 8px;font-size:1.6rem}
header p{margin:4px 0;color:var(--mut);max-width:70ch}
nav{max-width:1100px;margin:0 auto;padding:4px 20px;display:flex;flex-wrap:wrap;gap:6px 14px;font-size:.9rem}
main{max-width:1100px;margin:0 auto;padding:16px 20px 48px;display:grid;gap:20px}
h2.band{margin:18px 0 0;font-size:1.3rem;border-bottom:1px solid var(--line);padding-bottom:4px}
.card{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;align-items:start}
.card img{width:100%;height:auto;border:1px solid var(--line);border-radius:4px;background:#fff}
h3{margin:0 0 10px;font-size:1.15rem}
h3 .n{display:inline-block;min-width:1.8em;color:var(--mut);font-weight:400}
a{color:var(--acc)}
dl{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;margin:0}
dt{color:var(--mut)}dd{margin:0}
.short{margin:12px 0 4px;font-style:italic}
.links{margin:6px 0 0;font-size:.9rem}
@media(max-width:700px){.card{grid-template-columns:1fr}}"""


def crop(o, scans, dest):
    path = os.path.join(scans, o["scan"].replace(",", "_"))
    im = Image.open(path).convert("RGB")
    w, h = im.size
    s = h / 2592
    x0, x1 = XR[o["pos"]]
    x0, x1 = max(0, round(x0 * w / 3685) - 30), min(w, round(x1 * w / 3685) + 30)
    y0, y1 = round(o["y0"] * s), round(o["y1"] * s)
    pad = round(110 * s)
    top, bot = max(0, y0 - pad), min(h, y1 + pad)
    c = im.crop((x0, top, x1, bot))
    k = 1 / s if s < 0.9 else 1
    if s < 0.9:
        c = c.resize((round(c.size[0] * k), round(c.size[1] * k)))
    ImageDraw.Draw(c).rectangle((2, round((y0 - top) * k), 9, round((y1 - top) * k)), fill=(200, 30, 30))
    c.save(dest, quality=84)


def card(n, o, korrektur):
    url = "https://de.wikisource.org/wiki/RE:" + urllib.parse.quote(o["lemma"].replace(" ", "_"))
    return f'''<article class="card" id="a{o['id']}">
<img src="img/{n:03d}.jpg" alt="Scan: {html.escape(o['lemma'])}" loading="lazy">
<div class="info">
<h3><span class="n">{o['id']}</span> <a href="{url}">RE:{html.escape(o['lemma'])}</a></h3>
<dl>
<dt>Band / Spalte</dt><dd>{html.escape(o['band'])}, Sp. {o['column']}</dd>
<dt>Autor</dt><dd>{html.escape(o['author'])} (gemeinfrei ab {o['free_from']})</dd>
<dt>Länge im Druck</dt><dd>≈ {o['lines']} Zeilen</dd>
<dt>Artikel auf der Spalte</dt><dd>{o['on_column']}</dd>
<dt>Korrekturstand</dt><dd>{html.escape(korrektur)}</dd>
</dl>
<p class="short">{html.escape(o.get('short') or '')}</p>
<p class="links"><a href="https://elexikon.ch/meyers/RE/{urllib.parse.quote(o['scan'])}">Scan (Doppelseite)</a></p>
</div></article>'''


def page(title, intro, items, korr):
    bands = list(dict.fromkeys(o["band"] for _, o in items))
    nav = " ".join(f'<a href="#b-{re.sub("[^A-Za-z0-9]", "", b)}">{html.escape(b)}</a>' for b in bands)
    body, last = [], None
    for n, o in items:
        if o["band"] != last:
            body.append(f'<h2 class="band" id="b-{re.sub("[^A-Za-z0-9]", "", o["band"])}">Band {html.escape(o["band"])}</h2>')
            last = o["band"]
        body.append(card(n, o, korr.get(o["id"], "?")))
    return f'''<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="claude:search" content="Prüfliste kurzer Artikel der Pauly-Wissowa Realencyclopädie auf de.wikisource, gruppiert nach Band, die vermutlich keine Schöpfungshöhe haben. Jede Karte zeigt einen Scan-Ausschnitt der gedruckten Spalte mit rotem Balken, dazu Autor, Gemeinfrei-Jahr und Zeilenzahl. Responsives Kartenraster, helles und dunkles Layout.">
<style>
{CSS}
</style>
</head>
<body>
<header>
<h1>{html.escape(title)}</h1>
<p>{intro}</p>
<p>Nur Vorschläge – das Flag wird pro Artikel manuell entschieden. Der rote Balken markiert den Artikel.</p>
</header>
<nav>{nav}</nav>
<main>
{chr(10).join(body)}
</main>
</body>
</html>
'''


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("scans")
    ap.add_argument("--out")
    ap.add_argument("--max-lines", type=int, default=5)
    ap.add_argument("--per-page", type=int, default=200)
    ap.add_argument("--title", default="KEINE_SCHÖPFUNGSHÖHE – Kandidaten (RE)")
    ap.add_argument("--exclude", nargs="*", default=[])
    args = ap.parse_args()
    work, scans = os.path.abspath(args.work), os.path.abspath(args.scans)
    out = os.path.abspath(args.out or os.path.join(work, "page"))

    rows = {o["id"]: o for o in load(os.path.join(work, "short.json"))}
    res = {}
    for f in sorted(glob.glob(os.path.join(work, "res_*.json"))):
        for r in load(f):
            res[r["id"]] = r
    ok, seen, dropped = [], set(), []
    for i, o in rows.items():
        r = res.get(i)
        why = None
        if not r:
            why = "no agent answer"
        elif not r["found"]:
            why = "not found on scan"
        elif r["lines"] > args.max_lines:
            why = f"{r['lines']} lines"
        elif any(w in r["note"] for w in BAD_NOTES):
            why = "note: " + r["note"]
        elif o["lemma"] in args.exclude:
            why = "excluded"
        elif (o["band"], o["column"], r["y0"], r["y1"]) in seen:
            why = "same printed entry as an earlier article"
        if why:
            dropped.append((o["band"], o["lemma"], why))
            continue
        seen.add((o["band"], o["column"], r["y0"], r["y1"]))
        ok.append(dict(o, y0=r["y0"], y1=r["y1"], lines=r["lines"], note=r["note"]))
    save(os.path.join(work, "ok_final.json"), ok)
    print(f"{len(ok)} kept, {len(dropped)} dropped")
    for d in dropped:
        print("  drop", *d)

    korr = {}
    items_all = list(enumerate(ok, 1))
    parts = [items_all[i:i + args.per_page] for i in range(0, len(items_all), args.per_page)] or [[]]
    for pi, items in enumerate(parts, 1):
        d = out if len(parts) == 1 else os.path.join(out, f"part{pi}")
        os.makedirs(os.path.join(d, "img"), exist_ok=True)
        for n, o in items:
            crop(o, scans, os.path.join(d, "img", f"{n:03d}.jpg"))
            blk = band_block(load(os.path.join(work, "texts.json")).get(o["lemma"]), o["band"])
            m = re.search(r"KORREKTURSTAND=(\w+)", blk[0]) if blk else None
            korr[o["id"]] = m.group(1) if m else "?"
        bands = sorted({o["band"] for _, o in items})
        intro = (f"{len(items)} Kandidaten aus den Bänden {html.escape(', '.join(bands))}: einspaltige Artikel zwischen zwei "
                 f"Nachbarartikeln derselben Spalte, Autor noch nicht gemeinfrei, Flag noch nicht gesetzt, Block existiert im "
                 f"Wiki. Länge anhand des Scans geprüft (höchstens {args.max_lines} Zeilen).")
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page(args.title + (f" – Teil {pi}" if len(parts) > 1 else ""), intro, items, korr))
        print("wrote", d, len(items), "cards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
