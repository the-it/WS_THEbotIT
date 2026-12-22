#!/usr/bin/env python3
"""Step 3b: decode the fetched spreads, cut one ruler-marked column image per article column and
write the input files for the verification agents.

Usage: make_columns.py <work_dir> <scans_dir> [--per-agent 12]

- decodes <scans_dir>/b64/*.json into <scans_dir>/<name>.png (underscore instead of comma),
- <work_dir>/cols/cNN.png: the column (+30 px margin) rescaled to 2592 px height, with a red ruler
  (a number every 100 px) at the left edge so that agents can read y coordinates directly,
- <work_dir>/agent_K.txt: list of column images and, per image, the articles (id, lemma, wiki text),
- <work_dir>/agent_prompt.txt: the prompt for the agents (SKILL.md, step 4),
- short.json gets `colfile` per article.
"""
import argparse
import base64
import os

from PIL import Image, ImageDraw, ImageFont

from ksch_common import XR, load, save


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("scans")
    ap.add_argument("--per-agent", type=int, default=12)
    args = ap.parse_args()
    work, scans = os.path.abspath(args.work), os.path.abspath(args.scans)

    bdir = os.path.join(scans, "b64")
    for f in sorted(os.listdir(bdir)) if os.path.isdir(bdir) else []:
        for name, b in load(os.path.join(bdir, f)).items():
            target = os.path.join(scans, name.replace(",", "_"))
            if b.startswith("ERR"):
                print("FAILED", name, b)
            elif not os.path.exists(target):
                with open(target, "wb") as fh:
                    fh.write(base64.b64decode(b))

    rows = load(os.path.join(work, "short.json"))
    os.makedirs(os.path.join(work, "cols"), exist_ok=True)
    font = ImageFont.load_default(size=22)
    colfile: dict = {}
    for o in rows:
        key = (o["band"], o["column"])
        if key not in colfile:
            path = os.path.join(scans, o["scan"].replace(",", "_"))
            if not os.path.exists(path):
                print("MISSING scan", o["scan"], "for", o["lemma"])
                continue
            im = Image.open(path).convert("RGB")
            w, h = im.size
            x0, x1 = XR[o["pos"]]
            x0, x1 = max(0, round(x0 * w / 3685) - 30), min(w, round(x1 * w / 3685) + 30)
            s = h / 2592
            c = im.crop((x0, 0, x1, h))
            if abs(s - 1) > 0.01:  # some spreads are smaller; normalise to 2592 px height
                c = c.resize((round((x1 - x0) / s), 2592))
            d = ImageDraw.Draw(c)
            for y in range(0, 2592, 100):
                d.line((0, y, 28, y), fill=(220, 0, 0), width=2)
                d.text((2, y + 2), str(y), fill=(220, 0, 0), font=font)
            fn = os.path.join(work, "cols", f"c{len(colfile):03d}.png")
            c.save(fn)
            colfile[key] = fn
        o["colfile"] = colfile.get(key)
    save(os.path.join(work, "short.json"), rows)

    cols = list(dict.fromkeys(o["colfile"] for o in rows if o["colfile"]))
    chunks = [cols[i:i + args.per_agent] for i in range(0, len(cols), args.per_agent)]
    for k, ch in enumerate(chunks):
        lines = []
        for cf in ch:
            lines.append(f"COLUMN IMAGE: {cf}")
            for o in rows:
                if o["colfile"] == cf:
                    lines.append(f"  id={o['id']} lemma='{o['lemma']}' (RE {o['band']}, column {o['column']}) "
                                 f"expected wiki text: {o['body']!r}")
            lines.append("")
        with open(os.path.join(work, f"agent_{k}.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
    prompt = (
        "Read-only image task. Do NOT edit any files and do NOT use the network. Use only the Read tool.\n\n"
        "Input list: <INPUT_FILE>\n"
        "It names column images (PNG, one printed column of the German encyclopedia Pauly-Wissowa RE, about "
        "950x2592 px) and, per image, short articles (id, lemma, and the expected text from the wiki). Each image "
        "has a red ruler on its left edge: red numbers every 100 px give the y coordinate in ORIGINAL image pixels "
        "(use these numbers, not the displayed scale).\n\n"
        "For EACH listed article, Read its column image and find the article on it (the printed entry whose text "
        "matches the expected wiki text; entries often start with a bold headword or a number like '4)'). Report:\n"
        "- y0, y1: tight top and bottom y (original pixels, from the ruler) of the article's text including its "
        "author signature in [brackets] if that belongs to it (a signature that only appears after the last of "
        "several numbered siblings is not included: then only the article's own text lines).\n"
        "- lines: number of printed text lines of the article itself, NOT counting a separate signature line.\n"
        "- found: true if you are confident the located entry is this article; false otherwise.\n"
        "- note: one short phrase if something is odd (article runs over the column edge, text differs strongly "
        "from the wiki text, entry much longer than expected, etc.).\n\n"
        'Answer with ONLY a JSON array, one object per article: {"id":..,"y0":..,"y1":..,"lines":..,'
        '"found":true,"note":""}. Be precise with y values; check them against the ruler numbers.\n')
    with open(os.path.join(work, "agent_prompt.txt"), "w", encoding="utf-8") as fh:
        fh.write(prompt)
    print(f"{len(cols)} column images; {len(chunks)} agent input files: {work}/agent_0.txt ...")
    print(f"save each agent's JSON answer as {work}/res_K.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
