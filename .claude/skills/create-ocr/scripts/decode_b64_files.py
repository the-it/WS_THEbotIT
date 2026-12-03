#!/usr/bin/env python3
"""Decode browser-fetched base64 batches into files.

Usage: decode_b64_files.py <batch.json> [<batch.json> ...] <outdir>

Each <batch.json> is what the in-browser fetch loop returned via the `filename:`
parameter: a JSON object mapping filename -> base64 content, e.g.
{"VII A,1_0752.png": "iVBORw0...", "Tubantes.txt": "..."} .
(A wrapping {"files": {...}} object is accepted too.) The last argument is the
output directory; every argument before it is a result file.

PNG payloads are verified by magic number; everything is written into <outdir>
with the mapping key as filename (subdirectories are not allowed). Only problems
are printed, plus one summary line per result file.
"""
import base64
import json
import os
import sys

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def decode_file(batch_path: str, outdir: str):
    """Returns (written, total) for one result file; prints failures."""
    with open(batch_path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, str):  # browser_evaluate saves JSON.stringify output re-quoted
        data = json.loads(data)
    if isinstance(data, dict) and isinstance(data.get("errs"), list) and data["errs"]:
        for e in data["errs"]:
            print(f"FETCH-ERR  {e}")
    if isinstance(data, dict) and isinstance(data.get("files"), dict):
        data = data["files"]
    if not isinstance(data, dict) or not data:
        print(f"ERROR {batch_path}: not a non-empty filename->base64 object")
        return 0, 0
    written = 0
    for name, b64 in data.items():
        if os.path.basename(name) != name:
            print(f"SKIP  {name}: subdirectories not allowed")
            continue
        try:
            blob = base64.b64decode(b64, validate=True)
        except Exception as exc:  # noqa: BLE001 - report and continue
            print(f"FAIL  {name}: base64 decode error: {exc}")
            continue
        if name.lower().endswith(".png") and not blob.startswith(PNG_MAGIC):
            print(f"FAIL  {name}: not a PNG (starts with {blob[:60]!r}) — Cloudflare block page?")
            continue
        with open(os.path.join(outdir, name), "wb") as out:
            out.write(blob)
        written += 1
    return written, len(data)


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    *results, outdir = sys.argv[1:]
    os.makedirs(outdir, exist_ok=True)
    bad = 0
    for path in results:
        written, total = decode_file(path, outdir)
        print(f"{os.path.basename(path)}: {written}/{total} written to {outdir}")
        bad += total - written or (0 if total else 1)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
