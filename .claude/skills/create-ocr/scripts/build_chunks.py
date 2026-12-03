#!/usr/bin/env python3
"""Split the batch into fan-out chunks and render one ocr-proofreader prompt per chunk.

Usage: build_chunks.py <batch> [--chunks 10] [--only <titles.txt>] [--max-span 16]

Articles longer than --max-span columns are split into column-range PART entries
(out/<f>.partNN.wikitext + .partNN.notes.json, listed in parts.json); after the fan-out
`stitch_parts.py --batch <batch>` assembles them into the normal out/<f>.wikitext and
notes.json, so run_checks.py and apply_edits.py need no special case.

Reads <batch>/manifest.json, checks every article's local inputs, and writes
  chunks/chunk_NN.json  the articles of each chunk (paths, meta, scan sizes)
  prompts.json          [{description, lemmas, model, prompt}] - one Agent call each,
                        subagent_type "ocr-proofreader", model = the entry's "model"
  not_ready.json        articles held back (missing/empty column text, missing or
                        blank placeholder scan) - re-fetch, or use the 4-column spread
  crops/<HHMMSS>_chunk_NN/  one private crop dir per chunk and run
Every chunk runs on sonnet (see SKILL.md "Fan-out"); the "model" field stays in
prompts.json so the Agent call passes it through unchanged.
Chunks are balanced by column count (largest article first into the lightest
chunk). --only restricts to the given titles, e.g. to re-spawn articles whose
out/ files are missing (idempotent; stay within 10 subagents per batch).
"""
import argparse
import glob
import os
import re
import string
import sys
import time

from common import col_key, load_json, save_json
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CROP = os.path.normpath(os.path.join(HERE, "..", "..", "re-stammdaten-check", "scripts", "crop.py"))
PYTHON = sys.executable  # run this script with the repo venv python (has Pillow)
MIN_SCAN_BYTES = 5000  # real column PNGs are 100 KB+; a ~1 KB file is eLexikon's blank placeholder

ARTICLE = """Article $i: $title
  skeleton: $skel
  column text(s): $coltexts
  scan PNG(s): $scans
  BAND=$band  SPALTE_START=$start  SPALTE_END=$end
  out: $out
  notes: $notes"""


PART_ARTICLE = """Article $i: $title - PART $part of $nparts (columns $first-$last of $start-$end)  [PART RULES apply]
  skeleton: $skel
  column text(s): $coltexts
  scan PNG(s): $scans
  BAND=$band  article SPALTE_START=$start  SPALTE_END=$end
  {{Seite}} lines inside your columns (copy exactly, each on its own line, in order):
$seite
  out: $out   (BODY text of your columns only)
  notes: $notes"""

MAX_SPAN = 16  # longer articles are split into column-range parts (stitch_parts.py --batch)


def split_parts(entry, cols, max_span):
    """Split a long article entry into parts of <= max_span columns (even sizes)."""
    span = entry["span"]
    if span <= max_span:
        return [entry]
    n = -(-span // max_span)
    size = -(-span // n)
    parts = []
    for k in range(n):
        lo, hi = k * size, min((k + 1) * size, span)
        if lo >= hi:
            break
        sub = set(cols[lo:hi])
        base = entry["out"][: -len(".wikitext")]
        nbase = entry["notes"][: -len(".notes.json")]
        parts.append({
            **entry, "part": k + 1, "nparts": n, "part_first": cols[lo], "part_last": cols[hi - 1],
            "span": hi - lo, "column_texts": entry["column_texts"][lo:hi], "scans": entry["scans"][lo:hi],
            "seite_lines": [ln for ln in entry["seite_lines"]
                            if int(re.match(r"\{\{Seite\|(\d+)", ln).group(1)) in sub],
            "out": f"{base}.part{k + 1:02d}.wikitext", "notes": f"{nbase}.part{k + 1:02d}.notes.json",
        })
    return parts


def article_entry(b, title, m):
    coltexts, scans, problems = [], [], []
    for col in m["cols"]:
        key = col_key(m["band"], col)
        ct = os.path.join(b, "coltext", key + ".txt")
        sc = os.path.join(b, "scans", key + ".png")
        if not os.path.exists(ct) or os.path.getsize(ct) < 20:
            problems.append(f"column text missing/empty: {key}")
        if not os.path.exists(sc) or os.path.getsize(sc) < MIN_SCAN_BYTES:
            problems.append(f"scan missing/blank (<{MIN_SCAN_BYTES} bytes): {key}")
            size = None
        else:
            with Image.open(sc) as im:
                size = list(im.size)
        coltexts.append(ct)
        scans.append({"path": sc, "size": size})
    return {
        "lemma": title, "band": m["band"], "spalte_start": m["spalte_start"],
        "spalte_end": m["spalte_end"], "span": len(m["cols"]),
        "skeleton": os.path.join(b, "skel", m["fname"] + ".wikitext"),
        "column_texts": coltexts, "scans": scans, "seite_lines": m["seite_lines"],
        "out": os.path.join(b, "out", m["fname"] + ".wikitext"),
        "notes": os.path.join(b, "out", m["fname"] + ".notes.json"),
    }, problems


def render(b, chunk, template, crops):
    blocks = []
    for i, a in enumerate(chunk, 1):
        end = a["spalte_end"] if a["spalte_end"] != a["spalte_start"] else "OFF"
        scans = ", ".join(f"{s['path']} ({s['size'][0]}x{s['size'][1]} px)" for s in a["scans"])
        if "part" in a:
            blocks.append(string.Template(PART_ARTICLE).substitute(
                i=i, title=a["lemma"], part=a["part"], nparts=a["nparts"], first=a["part_first"],
                last=a["part_last"], start=a["spalte_start"], end=end, skel=a["skeleton"],
                coltexts=", ".join(a["column_texts"]), scans=scans, band=a["band"],
                seite="\n".join("    " + ln for ln in a["seite_lines"]) or "    (none)",
                out=a["out"], notes=a["notes"]))
            continue
        blocks.append(string.Template(ARTICLE).substitute(
            i=i, title=a["lemma"], skel=a["skeleton"], coltexts=", ".join(a["column_texts"]),
            scans=scans, band=a["band"], start=a["spalte_start"], end=end,
            out=a["out"], notes=a["notes"]))
    return template.safe_substitute(batch=b, crop=CROP, python=PYTHON, n=len(chunk),
                                    crops=crops, articles="\n\n".join(blocks))


MODEL = "sonnet"


def balance(articles, n):
    """Largest article first into the lightest chunk. Returns (chunks, loads)."""
    chunks, load = [[] for _ in range(n)], [0] * n
    for a in sorted(articles, key=lambda a: -a["span"]):
        i = load.index(min(load))
        chunks[i].append(a)
        load[i] += a["span"]
    return chunks, load


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("batch")
    ap.add_argument("--chunks", type=int, default=10)
    ap.add_argument("--only", help="restrict to these titles (one per line)")
    ap.add_argument("--max-span", type=int, default=MAX_SPAN,
                    help="split articles longer than this many columns into parts (default %(default)s)")
    args = ap.parse_args()
    b = os.path.abspath(args.batch)
    manifest = load_json(os.path.join(b, "manifest.json"))
    if args.only:
        with open(args.only, encoding="utf-8") as fh:
            wanted = {ln.strip() for ln in fh if ln.strip()}
        manifest = {t: m for t, m in manifest.items() if t in wanted}

    ready, not_ready, parts_map = [], {}, {}
    for title, m in manifest.items():
        entry, problems = article_entry(b, title, m)
        if problems:
            not_ready[title] = problems
            continue
        parts = split_parts(entry, m["cols"], args.max_span)
        if len(parts) > 1:
            parts_map[title] = [{"out": p["out"], "notes": p["notes"]} for p in parts]
            print(f"{title}: {entry['span']} columns -> {len(parts)} parts")
        ready.extend(parts)
    save_json(os.path.join(b, "parts.json"), parts_map)

    chunks, load = balance(ready, min(args.chunks, len(ready)))
    n = len(chunks)

    os.makedirs(os.path.join(b, "chunks"), exist_ok=True)
    os.makedirs(os.path.join(b, "out"), exist_ok=True)
    for old in glob.glob(os.path.join(b, "chunks", "chunk_*.json")):
        os.remove(old)
    with open(os.path.join(HERE, "prompt_template.md"), encoding="utf-8") as fh:
        template = string.Template(fh.read())
    # One crop dir per chunk and run: parallel subagents (and re-spawns next to a
    # still-running chunk) must never overwrite or read each other's crops.
    run = time.strftime("%H%M%S")
    prompts = []
    for i, chunk in enumerate(chunks):
        save_json(os.path.join(b, "chunks", f"chunk_{i:02d}.json"), chunk)
        crops = os.path.join(b, "crops", f"{run}_chunk_{i:02d}")
        os.makedirs(crops, exist_ok=True)
        names = ", ".join(a["lemma"].removeprefix("RE:") for a in chunk)
        prompts.append({"description": f"OCR chunk {i:02d} ({MODEL})"[:40], "lemmas": names,
                        "model": MODEL, "prompt": render(b, chunk, template, crops)})
        print(f"chunk_{i:02d}: {MODEL:6s} {len(chunk)} articles, {load[i]} columns")
    save_json(os.path.join(b, "prompts.json"), prompts)
    save_json(os.path.join(b, "not_ready.json"), not_ready)
    print(f"{len(ready)} ready in {n} chunks; {len(not_ready)} not ready")
    for t, p in not_ready.items():
        print(f"  NOT READY {t}: {'; '.join(p)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
