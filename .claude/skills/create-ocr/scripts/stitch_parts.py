#!/usr/bin/env python3
"""Assemble long articles from body parts proofread by several subagents.

Usage:
  stitch_parts.py --batch <batch>                       # all split articles of a batch
  stitch_parts.py <skeleton.wikitext> <out.wikitext> <part1.wikitext> [<part2> ...]

Batch mode: build_chunks.py splits articles longer than --max-span columns into
column-range parts and lists them in <batch>/parts.json. Each subagent writes only its
BODY part (the proofread text of its columns, including the {{Seite}} lines inside its
range; part 1 starts with the bold headword). This script then writes the normal
out/<f>.wikitext and out/<f>.notes.json for every article whose parts are all present
(status "ok"; a failed or missing part gives a notes.json with that part's status, so
run_checks.py reports it). Single mode stitches explicit files (no notes merge).

Parts are joined with a single newline, so a paragraph break at a part boundary must be
inside a part as a blank line. KORREKTURSTAND is flipped, the target block's headword/
[...]/{{Seite}} body is replaced with the joined parts, an "== Anmerkungen (Wikisource) =="
+ <references /> block is added after {{REAutor}} when the parts carry <ref> tags,
and {{REAutor}}, categories and sibling blocks stay byte-identical. Run
fix_seite_ownline.py (joins hyphens at part boundaries) and run_checks.py afterwards.
"""
import argparse
import os

from common import load_json, save_json, target_info

ANMERKUNGEN = ["== Anmerkungen (Wikisource) ==", "<references />"]


def stitch(skel: str, parts: list) -> str:
    info = target_info(skel)
    lines = info["lines"]
    block_end, body_end = info["body_start"], info["autor_line"]
    # flip only inside the target block (earlier sibling blocks may be unvollständig too)
    head = [ln.replace("|KORREKTURSTAND=unvollständig", "|KORREKTURSTAND=unkorrigiert")
            if info["block_start"] <= i < block_end else ln
            for i, ln in enumerate(lines[:block_end])]
    lead_in = [ln for ln in info["body"] if ln.lstrip().startswith(":") and "zum Art." in ln]
    tail = lines[body_end:]
    joined = "\n".join(p.strip("\n") for p in parts)
    if "<ref" in joined and not any("<references" in ln or "{{references" in ln for ln in tail):
        tail = tail[:1] + ANMERKUNGEN + tail[1:]
    new = head + lead_in + [joined] + tail
    return "\n".join(new) + ("\n" if skel.endswith("\n") else "")


def merge_notes(title: str, notes: list) -> dict:
    """One notes.json for the article from the notes of its parts."""
    for k, n in enumerate(notes, 1):
        if n is None:
            return {"lemma": title, "status": "skip", "reason": f"part {k} has no notes.json (re-spawn)"}
    bad = next((n for n in notes if n.get("status") != "ok"), None)
    if bad:
        return {**bad, "lemma": title}
    merged = {"lemma": title, "status": "ok", "reason": "", "end_check": notes[-1].get("end_check", ""),
              "uncertain": [u for n in notes for u in n.get("uncertain", [])],
              "fixes": {"parts": len(notes)}}
    fixes = {}
    for n in notes:
        sf = n.get("stammdaten_fix")
        if not sf:
            continue
        fixes.setdefault("fields", {}).update(sf.get("fields", {}))
        fixes["evidence"] = "; ".join(x for x in (fixes.get("evidence"), sf.get("evidence")) if x)
        fixes.setdefault("neighbours", {}).update(sf.get("neighbours", {}))
    if fixes:
        merged["stammdaten_fix"] = fixes
    stamm = [n["stammbaum"] for n in notes if n.get("stammbaum")]
    if stamm:
        merged["stammbaum"] = stamm[0]
    return merged


def batch_mode(b: str) -> int:
    manifest = load_json(os.path.join(b, "manifest.json"))
    parts_map = load_json(os.path.join(b, "parts.json"))
    for title, parts in parts_map.items():
        f = manifest[title]["fname"]
        notes = [load_json(p["notes"]) if os.path.exists(p["notes"]) else None for p in parts]
        merged = merge_notes(title, notes)
        save_json(os.path.join(b, "out", f + ".notes.json"), merged)
        if merged["status"] != "ok":
            print(f"{title}: {merged['status']} - {merged.get('reason', '')}")
            continue
        missing = [p["out"] for p in parts if not os.path.exists(p["out"])]
        if missing:
            save_json(os.path.join(b, "out", f + ".notes.json"),
                      {"lemma": title, "status": "skip", "reason": f"missing part files: {missing}"})
            print(f"{title}: missing part files")
            continue
        with open(os.path.join(b, "skel_ref", f + ".wikitext"), encoding="utf-8") as fh:
            skel = fh.read()
        texts = []
        for p in parts:
            with open(p["out"], encoding="utf-8") as fh:
                texts.append(fh.read())
        out = stitch(skel, texts)
        with open(os.path.join(b, "out", f + ".wikitext"), "w", encoding="utf-8") as fh:
            fh.write(out)
        print(f"{title}: stitched {len(parts)} parts, {len(out)} chars")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--batch", help="stitch every split article listed in <batch>/parts.json")
    ap.add_argument("files", nargs="*", help="skeleton out part1 [part2 ...] (single mode)")
    args = ap.parse_args()
    if args.batch:
        return batch_mode(args.batch)
    if len(args.files) < 3:
        ap.error("single mode needs <skeleton> <out> <part1> [<part2> ...]")
    skel_path, out_path, *part_paths = args.files
    with open(skel_path, encoding="utf-8") as fh:
        skel = fh.read()
    texts = []
    for p in part_paths:
        with open(p, encoding="utf-8") as fh:
            texts.append(fh.read())
    text = stitch(skel, texts)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {out_path}: {len(texts)} parts, {len(text)} chars")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
