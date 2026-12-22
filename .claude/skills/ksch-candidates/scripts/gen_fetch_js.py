#!/usr/bin/env python3
"""Step 3a: print one browser_evaluate payload per batch of 8 scan spreads still missing.

Usage: gen_fetch_js.py <work_dir> <scans_dir>

Reads <work_dir>/scans_needed.json, skips spreads already in <scans_dir> (shared cache between
runs), and for every batch of 8 prints the `function` text and the absolute `filename` for
the Playwright MCP tool `browser_evaluate` (format json). Run the batches one after another
in the browser tab that already passed Cloudflare on elexikon.ch (see SKILL.md).
"""
import json
import os
import sys

from ksch_common import load


def main() -> int:
    work, scans = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    os.makedirs(os.path.join(scans, "b64"), exist_ok=True)
    have = set(os.listdir(scans))
    need = [n for n in load(os.path.join(work, "scans_needed.json")) if n.replace(",", "_") not in have]
    print(f"{len(need)} spreads to fetch")
    tag = os.path.basename(work)
    for k in range(0, len(need), 8):
        names = need[k:k + 8]
        js = ("async () => { const names = " + json.dumps(names) + "; const out = {}; let fails = 0; "
              "for (const n of names) { const r = await fetch('/meyers/RE/' + encodeURIComponent(n), "
              "{credentials: 'include'}); if (!r.ok) { out[n] = 'ERR' + r.status; if (++fails >= 3) break; continue; } "
              "const buf = new Uint8Array(await r.arrayBuffer()); let s = ''; "
              "for (let i = 0; i < buf.length; i += 8192) s += String.fromCharCode.apply(null, buf.subarray(i, i + 8192)); "
              "out[n] = btoa(s); await new Promise(f => setTimeout(f, 700)); } return out; }")
        print(f"\n=== batch {k // 8 + 1}: filename={os.path.join(scans, 'b64', f'{tag}_{k // 8 + 1}.json')}")
        print(js)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
