---
name: create-ocr
description: >-
  Fill incomplete ("unvollständig") RE (Pauly Realencyclopädie) articles on de.wikisource
  with the enriched OCR text from elexikon.ch: fetch the article's OCR wikitext and the
  column scans, proofread the text word-by-word against the scans, insert it page by page
  keeping the {{Seite|…}} separators, and set KORREKTURSTAND to "unkorrigiert". Use whenever
  the user wants to create/insert OCR for RE articles, fill unvollständig RE articles, work
  through the "RE:Unvollständig" category/PetScan worklist, or says "create OCR" for RE
  lemmas.
---

# RE create-OCR — fill "unvollständig" articles from eLexikon

An *unvollständig* RE article on **de.wikisource.org** is a metadata skeleton: a
`{{REDaten}}` block, the bold headword, a `[...]` placeholder, pre-generated
`{{Seite|…}}` column separators, `{{REAutor|…}}`, and categories. This skill replaces the
placeholder with the **eLexikon enriched OCR text**, proofread **word-by-word against the
printed column scans**, and flips `KORREKTURSTAND=unvollständig` → `unkorrigiert`.
Everything else in the skeleton (Stammdaten, `{{Seite}}` lines, `{{REAutor}}`, categories)
stays byte-identical in the OCR edit. **Stammdaten errors found on the scan are fixed, not
skipped**: they go in a separate, scan-verified edit *before* the OCR edit (see "Stammdaten
fixes" below).

## Shared machinery — reuse `re-stammdaten-check`

Read `../re-stammdaten-check/SKILL.md` for the infrastructure and reuse it; don't
re-derive:

- **Edits:** the edit pass runs as the bot account **THEbotIT** via **pywikibot** — see
  "Making edits (pywikibot as THEbotIT)" in the stammdaten skill. No browser login is
  needed for wikisource at all; the Playwright browser is only used to reach eLexikon
  (no login there either, just the Cloudflare clearance below). Playwright MCP tools are
  deferred — load them with ToolSearch.
- **Reading wikisource:** not behind Cloudflare — `curl …action=raw` for a few pages,
  bulk via the query API (50 titles/POST, descriptive User-Agent). PetScan gives titles
  with underscores, the API returns spaces.
- **elexikon.ch is behind Cloudflare:** only the browser session can fetch from it (curl
  fails even with the cookie — TLS fingerprinting). Navigate once to any elexikon page,
  `browser_wait_for {time: 6}`; after that, in-page `fetch(url, {credentials:'include'})`
  works for every elexikon URL. On ~3 consecutive 403s, re-navigate + wait 10 and resume.
- `../re-stammdaten-check/scripts/fetch_wikitext.py` (bulk wikitext+meta) and
  `scripts/crop.py` (zoom into a scan region) are used below.

## Pipeline scripts — use these, don't write per-batch scripts

Every stage below has a reusable script in `scripts/`. Don't write new selection, manifest,
fetch, chunk, check, or edit scripts per batch; if a stage needs something new, extend the
script. All scripts take the **batch dir** as their first argument and share one layout
(documented in `scripts/common.py`): `skel_ref/` (clean snapshot), `skel/` (subagent copy),
`coltext/` and `scans/` (`<BAND>_<col:04d>.txt|.png`), `chunks/`, `out/`, plus JSON state
files. Each stage appends its skips with a reason to `skipped.json`. Run everything from the
repo root with the repo venv python. It has CA certs, Pillow and pywikibot. Write every command
out literally: replace `<YYYYMMDD>` with the batch date and set no shell variables. The user's
permission rules reject `$VAR`, globs and `&&` chains.

```
# 1  worklist: live PetScan per column-count bucket (1-2 first, then 3-4, 5-7, …) -> titles.txt
#    (raw dumps kept as petscan_<bucket>.json); API-filtered for Gemeinfreiheit + Stammdaten überprüfen
.venv/bin/python .claude/skills/create-ocr/scripts/petscan_titles.py .claude_work_dir/ocr_batch_<YYYYMMDD>/titles.txt --limit 600
# 1b open Artikelwunsch lemmas (skips "ok" / "OCR erstellt" lines); append them to titles.txt too
.venv/bin/python .claude/skills/create-ocr/scripts/artikelwunsch_titles.py .claude_work_dir/ocr_batch_<YYYYMMDD>/priority.txt
# 2  bulk wikitext + meta -> all_wikitext.json, all_meta.json
.venv/bin/python .claude/skills/re-stammdaten-check/scripts/fetch_wikitext.py .claude_work_dir/ocr_batch_<YYYYMMDD>/titles.txt .claude_work_dir/ocr_batch_<YYYYMMDD>
# 3  per-article guards; priority first, then shortest -> selected.json (--priority/--exclude optional)
.venv/bin/python .claude/skills/create-ocr/scripts/select_candidates.py .claude_work_dir/ocr_batch_<YYYYMMDD> --n 100 --priority .claude_work_dir/ocr_batch_<YYYYMMDD>/priority.txt
# 4  API legal guard: drops Gemeinfreiheit pages whose target block has no free TODESJAHR
.venv/bin/python .claude/skills/create-ocr/scripts/legal_guard.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 5  skel_ref/ + skel/ + manifest.json + columns.json
.venv/bin/python .claude/skills/create-ocr/scripts/build_manifest.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 6  browser_evaluate functions -> fetch_js/texts_NN.js, fetch_js/scans_NN.js (re-run resumes)
.venv/bin/python .claude/skills/create-ocr/scripts/gen_fetch_js.py .claude_work_dir/ocr_batch_<YYYYMMDD> --kind texts
.venv/bin/python .claude/skills/create-ocr/scripts/gen_fetch_js.py .claude_work_dir/ocr_batch_<YYYYMMDD> --kind scans
# 7  store the browser results (list every result file explicitly)
.venv/bin/python .claude/skills/create-ocr/scripts/save_coltexts.py .claude_work_dir/ocr_batch_<YYYYMMDD> .claude_work_dir/ocr_batch_<YYYYMMDD>/fetch_js/texts_01.result.json
.venv/bin/python .claude/skills/create-ocr/scripts/decode_b64_files.py .claude_work_dir/ocr_batch_<YYYYMMDD>/fetch_js/scans_01.result.json .claude_work_dir/ocr_batch_<YYYYMMDD>/scans
#    (several result files: list them all, the output dir is always the last argument)
# 8  input check (empty text, blank scan), scan sizes, <=10 balanced chunks, prompts.json
#    (every chunk runs on sonnet). Articles over 16 columns are split into column-range
#    parts automatically (--max-span N changes it; listed in parts.json).
.venv/bin/python .claude/skills/create-ocr/scripts/build_chunks.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 9  fan-out: one Agent call (subagent_type "ocr-proofreader", model = the entry's "model") per prompts.json entry -> out/
# 9b assemble the split long articles (out/<f>.partNN.* -> out/<f>.wikitext + notes.json); skip if parts.json is empty
.venv/bin/python .claude/skills/create-ocr/scripts/stitch_parts.py --batch .claude_work_dir/ocr_batch_<YYYYMMDD>
# 10 normalise agent output: inline {{Seite}} tags onto their own line, hyphens at column breaks
#    joined (each join is printed: check it on the scan), dropped Nachtrag lead-in ":" restored
.venv/bin/python .claude/skills/create-ocr/scripts/fix_seite_ownline.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 11 check_assembly vs skel_ref/ + ref-block audit + qa_audit content audits + Stammbaum/Stammdaten lists -> check_results.json
.venv/bin/python .claude/skills/create-ocr/scripts/run_checks.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 11b Stammdaten fixes (only if run_checks lists any): draft, verify each on the scan, dry run, --save;
#     then fetch new columns / re-spawn NEEDS_COLUMNS articles, and re-run step 11
.venv/bin/python .claude/skills/create-ocr/scripts/fix_stammdaten.py .claude_work_dir/ocr_batch_<YYYYMMDD> --collect
.venv/bin/python .claude/skills/create-ocr/scripts/fix_stammdaten.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 12 edit pass: dry run first, then the same command with --save (THEbotIT) -> edit_results.json
.venv/bin/python .claude/skills/create-ocr/scripts/apply_edits.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 13 Artikelwunsch "OCR erstellt" marks in one edit: dry run first, then with --save
.venv/bin/python .claude/skills/create-ocr/scripts/mark_artikelwunsch.py .claude_work_dir/ocr_batch_<YYYYMMDD>
# 14 always last, right before the report: cost in USD per 1000 bytes written
.venv/bin/python .claude/skills/create-ocr/scripts/cost_report.py .claude_work_dir/ocr_batch_<YYYYMMDD>
```

`stitch_parts.py --batch <batch>` assembles the long articles that `build_chunks.py` split
into column-range parts (one subagent prompt entry per part, body text only), merges the
parts' notes and adds the Anmerkungen block. `stitch_parts.py <skel> <out> <part1> …` does
the same for hand-built parts. Parts are ordinary entries in `prompts.json`: the 10-subagent
cap still holds, so a batch with many long articles needs a smaller `--n`.
`scripts/check_assembly.py` is the per-article structural check that `run_checks.py` wraps.

## Worklist & scope

- **Source:** PetScan, one **column-count bucket** at a time — categories
  `RE:Artikel nach Spalten <bucket>` **and** `RE:OCR möglich` (hidden maintenance cat for
  unvollständig articles that look public-domain; newline-separated, `%0D%0A`/`%0A` in the URL),
  dewikisource ns 0, no negcats:
  `https://petscan.wmcloud.org/?categories=RE%3AArtikel+nach+Spalten+1-2%0ARE%3AOCR+m%C3%B6glich&depth=1&sortby=title&language=de&project=wikisource&ns%5B0%5D=1&output_compatability=catscan&format=json&doit=`
  (results at `d['*'][0]['a']['*']`, each item has `title`). Buckets, smallest first: `1-2`,
  `3-4`, `5-7`, `8-12`, `13-20`, `21-50`, `51-100`, `101+` (set by `Modul:RE`
  `getColumnCountCat` from SPALTE_START/END).
- **Bucket escalation:** `petscan_titles.py` starts at `1-2`. It drops the copyright-guard and
  unverified-Stammdaten pages (below) *after* the query, and if fewer than `--limit` eligible
  titles remain it moves on to the next larger bucket and appends. So a bucket with no more
  free articles is skipped automatically. If `select_candidates.py` later passes fewer than N
  (guards drop more), re-run step 1 with `--first-bucket <next bucket>` (add already-hopeless
  titles via `--exclude`) and merge/replace `titles.txt`.
- **The query does not filter by copyright itself.** `petscan_titles.py` only drops pages in
  `RE:Stammdaten überprüfen` (API `prop=categories`). A page-level `Wikisource:Gemeinfreiheit …`
  category no longer drops a page: the copyright decision is per block (see guard 4), because a
  later `unvollständig` block may have a free author. `legal_guard.py` re-checks the final
  selection (step 4).
- The `Wikisource:Gemeinfreiheit` negcat is a **copyright guard**: articles in a
  `Wikisource:Gemeinfreiheit <year>` subcategory have authors not yet 71 years dead — their text
  must NOT be published. Never work on a lemma outside this filtered list, and re-check the guard
  per article (below) if the user hands you lemmas directly.
- The `RE:Stammdaten überprüfen` negcat **excludes articles whose metadata isn't verified yet**:
  their auto-generated `SPALTE_*`/`BAND` can be wrong, which makes the OCR insert fail (the
  scan column doesn't match, the article spans a column you didn't fetch, etc. — the exact cause
  of the skips in batch 2026-07-18). Let those go through `re-stammdaten-check` first. Keep this
  negcat: the rule "fix Stammdaten yourself" (below) covers errors you *encounter* in a batch, it
  does not widen the worklist.
- **Ask the user how many articles to work on if they didn't say.** If they named
  specific lemmas, use those.
- **Selection: shortest first.** Bulk-fetch the wikitext of the first few hundred
  worklist titles (`fetch_wikitext.py` accepts a one-title-per-line `.txt`), compute the
  column span (`1` if `SPALTE_END=OFF`, else `END−START+1`), and take the N shortest that
  pass the per-article guards. Short articles = few columns = quick proofreads.
  `select_candidates.py` does all of this. Run it with the repo venv python: the
  python.org Python on this Mac lacks CA certs.

### Alternative source: the Artikelwunsch (requested-articles) page

The requested-articles page
**`Paulys Realencyclopädie der classischen Altertumswissenschaft/Artikelwunsch`**
(dewikisource ns 0) is a **second worklist source, used in addition to the PetScan list** —
not a replacement. Always harvest its listed lemmas and merge them into the batch alongside
the PetScan worklist. **Work the Artikelwunsch lemmas first** (they're explicitly requested),
then continue with the shortest-first PetScan selection to fill out the batch size.

1. Fetch the page wikitext (`…action=raw`) and pull out every listed article — each is a
   wikilink. Keep only links whose target is a real RE lemma (starts with `RE:`); ignore
   plain text, section headings, and non-`RE:` links.
2. **Skip any line whose entry has the word `ok` appended** (the maintainers' "already
   handled" marker) — and likewise skip a line already carrying `OCR erstellt` from a
   previous run (idempotency).
3. For each remaining `RE:` lemma, bulk-fetch its wikitext + categories and apply the
   **per-article guards below**, plus one extra guard specific to this source:
   **`TODESJAHR` must be unset** (empty or `OFF`). A filled `TODESJAHR` means the author's
   death year is on record as a copyright watch → the text is not yet free → skip &
   report. (This is in addition to — not a replacement for — the `Wikisource:Gemeinfreiheit`
   category legal guard.)
4. OCR the qualifying lemmas through the normal pipeline (fetch → proofread → assemble →
   structural check → edit pass). Report the ones you skipped, with the failing criterion.
5. **After** the OCR edit pass succeeds for a lemma, mark it done on the Artikelwunsch
   page (`mark_artikelwunsch.py <batch>`, dry run first, then `--save`):
   in **one** additional pywikibot edit (as THEbotIT), append ` OCR erstellt` to the
   end of each successfully-created article's line. Guard per line: the line is still
   present and does not already say `OCR erstellt`; if the line moved or the page changed
   under you, re-fetch and re-match by lemma rather than by line number. Summary e.g.
   `OCR für gewünschte Artikel erstellt vermerkt`.

### Per-article guards (skip & report instead of forcing)

1. **Replaceable target body:** the body of the block being filled (between its REDaten and
   its `{{REAutor|…}}`) is replaced entirely when its **last line, ignoring pre-generated
   `{{Seite|…}}` lines, ends in a stub marker: `[...]` or `etc. etc.`**, with nothing after
   the marker (no trailing comment, no further text line). Text before the marker may be
   anything (bare headword, Nachtrag lead-in like
   `: S. 299, 48 zum Art. '''[[RE:Helvius 15|Helvius]]:'''`, or an older stub sentence): it is a
   stub and gets replaced by the OCR text. A completely **empty** body (e.g. `RE:Rufinus 39`)
   is also replaceable. Any other ending means someone wrote real text — skip. (Older stubs, esp. Nachträge, carry
   **no** pre-generated `{{Seite}}` lines — that's fine; see Assembly for generating them.)
2. **Pick the fillable block.** One `{{REDaten}}` block → fill it. **Nachtrag / multi-band
   pages stack several `{{REDaten}}` chains on one page** (e.g. a Supplement article plus a
   Register `BAND=R` stub, as on `RE:Helvius 15a`) — do **not** skip them. Choose
   as target the **first `KORREKTURSTAND=unvollständig` block that is eligible** (replaceable
   body per guard 1, valid SPALTE span, public-domain TODESJAHR per guard 4; an earlier block that
   fails any of these is passed over and a later one is taken) and fill only that block; every other block (its
   fields, body, and `{{REAutor}}`), including further `unvollständig` ones, stays
   byte-identical. Skip & report only if **no** `unvollständig` block is eligible.
   `NACHTRAG=ON` targets are fine — no NACHTRAG filter (`common.target_info` picks the block;
   `check_assembly.py` pairs blocks by position and finds the one that flipped).
3. `KORREKTURSTAND=unvollständig` (still).
4. **Legal guard, per block** (built on the bot's own classes `Article`, `REAuthor`, `Authors`,
   `Author.year_public_domain`, see `common.todesjahr_free` / `common.author_years_free`, so it follows
   `service.ws_re.public_domain`: death + 71, else birth + 151): the target block must be free per
   `Article.common_free`: `TODESJAHR` unset/`OFF` or <= current year − 71 (1955 in 2026), and
   `GEBURTSJAHR` (set by the bot's COPDTask when only a birth year is known, e.g. Herbert Meyer 1890
   → protected until 2041) unset or <= current year − 151. A block with a later year is skipped and
   the next eligible `unvollständig` block is tried. A page carrying a
   `Kategorie:Wikisource:Gemeinfreiheit…` category is still filled when the target block has such a
   numeric free TODESJAHR, or with TODESJAHR unset/`OFF` when the target's `{{REAutor}}` resolves
   via the author registry (`REAuthor` → `Authors.get_author_by_mapping(short_string, band)`) to
   authors whose `year_public_domain` is <= the current year (the category comes from another
   block). An author without death year is free once birth + 151 has passed (Karl Krause, b. 1865:
   2016). `{{REAutor|OFF}}` (no author) is always free. An unknown author, or one with neither life
   date, leaves the category unexplained and `legal_guard.py` drops the page. Skip & report if no
   block passes.
   **Decide the free status yourself, with the registry objects — do not hold an article and
   do not ask the user.** Whenever a scan shows a signature that is not the skeleton's
   (author-changing `REAutor` fix, a second signature on an addendum, an unfamiliar name), run
   `scripts/check_author_free.py "<BAND>" "<signature>" …`. It resolves each printed
   signature with `Authors.get_author_by_mapping` and prints `year_public_domain` and a
   FREE / PROTECTED / UNKNOWN verdict. All FREE → proceed (apply the Stammdaten fix, then the
   OCR edit). Any PROTECTED or UNKNOWN → hold the article in `hold/` and report the author and
   year; the user decides (e.g. `KEINE_SCHÖPFUNGSHÖHE=ON` for a short addendum, as for
   Phylomache / van der Kolf, free from 2027). Never set `KEINE_SCHÖPFUNGSHÖHE=ON` on your own.
   For an article with two signatures, every printed signature counts.
5. `VERWEIS=ON` articles are fine (tiny bodies like `'''2) s. Turba.'''`).
6. **eLexikon source exists:** some lemmas' columns have neither OCR text nor scan on
   eLexikon (empty per-column text, no PNG, and the 4-column spread fails too). Skip them
   silently: do not fan out, do not publish, do not retry. Known lemmas are listed in the
   user memory file `reference_create_ocr_no_elexikon_source.md` (as of 2026-11-04: Keras 5,
   Kerkinion, Königsverzeichnisse, Herotimos). Pass them to `select_candidates.py` via
   `--exclude`. When a batch finds a new such lemma, append it to that memory file and
   mention it in the report as "no eLexikon source", not as a failure.

## eLexikon endpoints (what to fetch)

- **Per-column text (primary — default to this):** `https://elexikon.ch/?Typ=REt&Text=<BAND-no-space>_<col>`
  (e.g. `VIIA,1_749`; the padded space form `VII+A,1_0749` also works). One printed column
  per page, article boundaries marked by `== RE:<lemma> ==` headings, letting you see the
  full run of neighbouring articles on that column. **Fetch this for every column, always
  — do not rely on the by-lemma cut.** The 2026-08 batch4 run found eLexikon's by-lemma
  cutter unreliable in a large minority of articles across nearly every chunk: silent
  mid-column truncation, wrong/adjacent-article content spliced in (predecessor's tail,
  successor's head), and mislabeled `== RE:… ==` headings — often in articles a
  by-lemma-only heuristic never flagged as suspect. Reading the column text (and the scan)
  yourself and cutting the article boundary at the real headword/signature is the only
  reliable way; treat any by-lemma text as a hint at best.
- **Whole-article enriched text (secondary — cross-check only):**
  `https://elexikon.ch/?Typ=REt&Text=<lemma>` with the wikisource lemma minus the `RE:`
  prefix, spaces→underscores (`Tuba_2`, `Tubantes`). The content is the **last `<pre>`
  inside `div.ml15`** (the first `<pre>` is a nav bar). When it agrees with the per-column
  text it saves proofreading time (it's the same OCR, already segmented and often correctly
  cut) — but confirm its opening and closing lines against the per-column text/scan before
  trusting its boundaries; don't use it as the sole source. The first line is a
  `RE:<lemma>` heading (drop it), and the printed end-signature `[…]` is already stripped
  (the skeleton's `{{REAutor}}` carries it — never re-add it to the body).
- **Column scans (for proofreading):**
  `https://elexikon.ch/meyers/REo/<dir>/<BAND>_<col %04d>.png` — one printed column per
  PNG (≈700–1000 px wide, full column height). `<dir>` is the **half-band letter**: `A`
  for `BAND=VII A,1` (→ `/meyers/REo/A/VII%20A,1_0752.png`, URL-encode the space), `_`
  for letterless bands like `BAND=VIII,1` (→ `/meyers/REo/_/VIII,1_0664.png`). If unsure,
  open `/?Typ=REo&Text=<BAND>_<col %04d>` once and read the `<img src>`. Fetch one PNG
  per column in `[SPALTE_START … SPALTE_END]`.
- **4-column spreads (context fallback):** `https://elexikon.ch/meyers/RE/<BAND-no-space>_<P>.png`
  with `P ≡ 1 (mod 4)` covering columns `P−2 … P+1` (see the stammdaten skill).

### Bulk-fetch pattern (main session, one `browser_evaluate` loop)

Subagents cannot reach elexikon — **pre-fetch everything to local files**, then fan out.
`gen_fetch_js.py` writes the loops below as ready-to-paste functions. Read each
`fetch_js/<kind>_NN.js` and pass its content as the `function` of one `browser_evaluate`
call, with `filename: <batch>/fetch_js/<kind>_NN.result.json`. In one evaluate call, loop
the columns (~700 ms pacing), save the results with the `filename:` parameter so multi-MB
blobs never enter your context:

- *Texts:* fetch **per-column** by default (one fetch per unique `<BAND>_<col>` in the
  batch, dedup across articles that share a column) — `fetch(url, {credentials:'include'})`
  → `DOMParser` → `[...doc.querySelectorAll('div.ml15 pre')].pop().textContent` → return
  `{"<BAND>_<col>": text}`. Optionally also fetch the by-lemma text per article for a
  quick cross-check, but the per-column text is what subagents should cut articles from.
- *Scans:* `fetch` → `arrayBuffer` → base64 (chunk `String.fromCharCode` in ~8 KB slices)
  → return `{"<BAND>_<col %04d>.png": b64}`; decode locally with
  `scripts/decode_b64_files.py <batch.json> <scansdir>`.
- The generated functions return `{files, errs}` and stop after 3 consecutive HTTP errors.
  Then re-navigate, wait 10 s, and re-run `gen_fetch_js.py`: it lists only the columns that
  are still missing.
- eLexikon serves a ~1 KB blank placeholder PNG for some single columns. `build_chunks.py`
  holds such articles back in `not_ready.json`. Fetch the 4-column spread for them instead.
- **Keep the Mac awake, but only briefly.** Unattended runs stall when macOS idles: browser
  fetches and `browser_wait_for` run up to 10× slow, and a long `browser_evaluate` can hit the
  MCP idle timeout (batch 2026-10-03 lost ~2 h). Start `caffeinate -dimsu -t 1800` with
  `run_in_background` right before a browser fetch phase (texts, scans). It ends itself after
  30 minutes, so the laptop can sleep again afterwards. Start it again before the next fetch
  phase if needed; do not run it for the whole batch.
- PetScan sometimes times out (300 s) or answers 502. Then build `titles.txt` from the
  previous batch's dump with `petscan_titles.py <titles.txt> --json <old batch>/petscan_<bucket>.json
  --limit N` (one bucket dump per call; merge the outputs). Take a larger N (e.g. 1200),
  because the dump's first titles are already done. `petscan_titles.py` re-filters the dump
  through the API (Gemeinfreiheit + `RE:Stammdaten überprüfen`), so a stale dump is safe; the
  live guards (`select_candidates.py`, `legal_guard.py`) still run afterwards.

## Assembly (per article)

Build the new page text from three parts, in place of the skeleton's headword + `[...]`
lines:

1. **Cut the article body from the per-column text**, not from the by-lemma text. The
   per-column text for each column in `[SPALTE_START, SPALTE_END]` contains every article
   printed on that column, separated by `== RE:<lemma> ==` headings (headings can
   themselves be mislabeled — trust the printed headword/signature on the scan over the
   heading string). Find this lemma's span across its column(s): start at its own heading
   (or, if the article's start column is shared with the tail of a Vorgänger, drop that
   leading tail entirely) and end at the Nachfolger's heading (or the scan's true end-of-
   article signature) — don't stop early just because the by-lemma cut suggested a shorter
   span. Strip BOM/zero-width chars (U+FEFF — one hides at the start of each column's
   text). Cross-check against the by-lemma text where it exists: if the two agree, it
   confirms the cut and saves rereading the scan line-by-line; where they disagree, the
   scan is the tiebreaker.
2. **Replace each eLexikon `{{Seite|N}}` line with the skeleton's exact `{{Seite|…}}`
   line for that N** — odd columns carry a `{{REIA|…}}` scan-link parameter that must
   survive (`{{Seite|753||{{REIA|VII A,1|753}}}}`). Every skeleton `{{Seite}}` line must
   be used exactly once, in order. A count/number mismatch usually means the skeleton's
   `SPALTE_*` values and eLexikon disagree — don't force it; verify against the scan
   and **fix the Stammdaten** (see "Stammdaten fixes" below), then assemble against the
   corrected span.
   Keep the `{{Seite}}` lines on their own line inside the running paragraph (no blank
   lines around them unless the print has a paragraph break there); if a word is
   hyphen-split across the column break, join it on the side where the larger part sits.
   **If the target block has no pre-generated `{{Seite}}` lines** (older Nachtrag stubs),
   generate them from eLexikon's placed breaks instead: one line per column break in
   `(SPALTE_START, SPALTE_END]` — none for the start column — so the count is
   `SPALTE_END − SPALTE_START`. Even column N → `{{Seite|N}}`; odd column N →
   `{{Seite|N||{{REIA|<BAND>|N}}}}` (e.g. `{{Seite|897||{{REIA|S III|897}}}}`), matching how
   published S III articles carry the scan link. Confirm every break column against the scans
   before trusting the count.
3. Everything else byte-identical: the **target** `{{REDaten}}` block with **only**
   `KORREKTURSTAND=unvollständig` → `unkorrigiert` changed, then the proofread body, then
   its `{{REAutor|…}}` and all trailing `[[Kategorie:…]]` lines unchanged (never remove
   maintenance categories — the user handles those). On a multi-block page, **only the target
   block flips and only its `[...]` is filled** — every sibling `{{REDaten}}` block, its body,
   and its `{{REAutor}}` stay byte-identical (`check_assembly.py` locates the target by the
   flip, not by position).
4. **Footnotes:** some eLexikon texts carry `<ref>…</ref>` tags plus a trailing
   `== Anmerkungen (Wikisource) ==` / `<references />` block. Keep the ref tags in the
   body, but move the Anmerkungen block to **after** `{{REAutor|…}}` (before any
   `[[Kategorie:…]]` lines) — that's where corrected RE articles put it (cf.
   `RE:Apollodoros 61`). Watch for OCR damage *inside* templates too, e.g. a
   `{{SperrSchrift|M. He-}}rennius` split mid-word by a line-break hyphen.

The opening bold headword comes from eLexikon **as printed** (e.g.
`'''Tubantes''' (im laterculus …`) and replaces the skeleton's bare `'''Tubantes'''` line.

## Genealogical Stammtafeln — use the `re-stammbaum` skill

If an article's scan or column text shows a printed genealogical stemma, **invoke the
`re-stammbaum` skill** and follow it. A stemma is not a reason to skip an article. That skill
owns the whole subject: deciding which article the tree belongs to (bad OCR splices page-wide
tables into the *preceding* article), the four placement patterns that mirror the print, the
`{{Stammbaum}}` row/connector syntax, plate `{{Seite}}` lines with Commons file names, and the
one expected `check_assembly.py` failure such a line causes.

**Do it in the same run, without asking.** An article flagged `stammbaum` is not held, not
reported as "needs the re-stammbaum skill", and the user is not asked for permission to use
it. After `run_checks.py`, load `re-stammbaum` and work every flagged article right away:
fetch the 4-column spread if the single PNG cuts the tree off, write the `{{Stammbaum}}`
rows, add the tree to `out/<lemma>.wikitext`, re-run `run_checks.py` (pass an expected
plate-line FAIL with `--allow-fail`), and save it in the normal edit pass. Report the tree in
the final report like any other fix. Only a tree whose ownership stays ambiguous after the
Makartatos check (see the skill) is held and reported.

## Proofread word-by-word against the scans

The target state is *unkorrigiert*, but the user wants a **full proofread** while
inserting: read every column PNG next to the text and make the text match the print
exactly. The column PNGs are legible but small — crop them into 3–4 vertical strips and
upscale with `../re-stammdaten-check/scripts/crop.py <png> 0 0.0 <img-width> 0.3 <out.png> 2`
(x in pixels — use the PNG's real width, it varies by band; y as height fractions).

Systematic OCR artifacts, all seen in real output — hunt for each:

- **Margin line-counters swallowed into the text.** The print numbers every 10th line
  (10, 20, … 60) in the column margin; OCR drops them mid-sentence
  (`Auf ''Tubanti'' führt 10 {{Polytonisch|Τούβαντοί}}`), sometimes mangled (`4·` for 40).
  Delete them — but confirm on the scan first: RE text is full of genuine numbers.
- **Hyphen line-breaks kept:** `Na-menb.`, `Germanen-stamm`, `Tam-fana` → rejoin per the
  scan (keep genuine hyphens).
- **False paragraph breaks** (blank line where the print runs on) → rejoin. Real
  paragraph breaks are rare in RE; long articles may have section heads — render
  those as the print shows them (see the gesperrt rule below: gemmen-style heads are
  `{{SperrSchrift|'''Münzen'''}}`, not plain text and not `{{Überschrift}}`).
- **Misreads**, Latin and especially Greek: `Reailex,`→`Reallex.`, `eich`→`sich`,
  `Genn.`→`Germ.`, `85fL`→`85ff.`, `Strab»`→`Strab.`. Verify every `{{Polytonisch|…}}`
  **letter by letter including breathings/accents** on a zoomed crop — OCR Greek is
  unreliable (`ὀάλπιγξ` where the print has `σάλπιγξ`), and Roman numerals get misread as
  Greek (`{{Polytonisch|CXIλΧΠ}}` for a printed `CXLVII`). A misspelled Greek word is a
  real error someone else has to find later — don't type Greek from memory.
- **Letter-spaced (gesperrt) words left unmarked — the most frequent proofreader miss**
  (RE:Gemmen: 23 of ~40 corrections by the human proofreader). eLexikon marks only SOME
  gesperrt words; the agents then copied that and never checked the rest. Wrap EVERY
  gesperrt word the scan shows, not only the ones eLexikon already wrapped:
  - spaced section/topic heads inside the article (`Münzen`, `Orient`, `Technik`, `Quellen`,
    `Steinbücher`, `Literatur`, `Darstellungen`, `antiken Namen`): print is gesperrt AND
    bold → `{{SperrSchrift|'''Münzen'''}}`; the surrounding sentence stays plain;
  - cited authors and people (`Ménant`, `Cades`, `Rose`, `Büsching`, `Volmar`, `Corsi`,
    `de Mély`, `Schrauf`, also inside a link: `[[Adolf Furtwängler|{{SperrSchrift|Furtwängler}}]]`);
  - peoples/foreign terms printed spaced (`Cheta`, `bouterolle`, `Intagli`, `Assyrien`).
  Bold-only (not spaced) is `'''…'''` alone. Decide per word on a 3x crop: spaced letters =
  wide gaps between letters, not just bold or italic. `C a r t n e y`, `Bruss-k e r n` →
  `{{SperrSchrift|McCartney}}`; a spaced word broken by a line-break hyphen → wrap both
  halves or the whole rejoined word per the scan.
- **Words, commas and ranges dropped by eLexikon** (RE:Gemmen: `Porphyr{,} Bergkristall`,
  `Taf. I {1–3}`, `{reihenweise}`, `engrav. {gems}`, `{Alexandrion}`, `''{gemmae}''`,
  `''iaspis {aërizusa}''`, even a whole sentence run `Ungleich größer ist die Zahl der
  Intagli …` and a whole paragraph `Die folgenden Halbedelsteine …`). OCR cuts at spaced or
  bold words and at italics. Proofread for OMISSIONS, not only misreads: for each line
  compare the scan's word sequence with the text, and after every gesperrt/bold/italic word
  re-check that the words right before and after it survive. Broken link targets
  (`[[RE:Antiphilos 6#Seite_…]]` split by a stray space, `[[RE:Iulius 154|…]]` unwrapped)
  are fixed from the link syntax, not dropped.
- Punctuation: `,low quotes‘`, dashes, `»«` — match the print.

**Keep the enrichment.** The `[[…|…]]` links, `{{RE siehe|…}}`, `#Seite_…` anchors and
italics are curated added value; the rule is that the **displayed text** must match the
print exactly. Fix display text inside links rather than deleting the link; don't invent
new links; drop a link only if its display text cannot be made to match the print, or if it
falls in one of the bogus classes of the template's LINK RULE: (a) word fragment, (b) German
common noun, (c) Greek word, (d) self/sibling headword link, (e) `Jos.` + chapter, "Col.",
"Trag.", (f) inside a book or journal title.

**Link handling in the fan-out (batch 2026-10-12c, 500 articles, sonnet).** Sonnet agents
dropped many valid author and `[[RE:…]]` links because they judged the targets wrong. When
told "keep regardless of target", they over-corrected the other way: they relinked common
nouns and self-links, kept a Megasthenes link on "Bd. XV S. 2311", and one agent's script
re-linked by counting links across the whole column, which grafts links from neighbouring
articles. Lessons:
- The template now carries the exact keep/remove rule (classes a–f) and a final link-diff
  pass restricted to the article's own segment. Don't send agents vaguer guidance on top of it.
  If you need to correct them, quote the class letters.
- Pass the template's rule unchanged. Don't send "keep regardless of target" or "judge the
  target".
- In the main loop, triage the `dropped link` WARNs by class. Restore the rest with a script
  that wraps the first unlinked whole-word occurrence of the display text in the article body.
  Text inside `{{SperrSchrift|…}}` needs the link around the template
  (`[[Immanuel Bekker|{{SperrSchrift|Bekker}}]]`). Re-run the checks first: many "drops" have
  already been restored by the agents' own link pass.
- Also audit *added* links (`qa_audit.py` only reports drops). Flag every out link whose target
  appears nowhere in the span's column texts, which means it was invented. Then sample the ones
  that appear only in a neighbour's segment. Mislabeled or stacked `== RE:… ==` headings make
  most of those false positives.

## Fan-out: one subagent per article, max 10 subagents

Subagents work **offline only** — local files + `crop.py`; no browser, no web, no wiki
edits (there is only one browser session, and it belongs to the main loop). **Always spawn
the fan-out subagents as the `ocr-proofreader` agent type** (pass
`subagent_type: "ocr-proofreader"` to the Agent tool for every fan-out subagent). That
definition (`.claude/agents/ocr-proofreader.md`) pins the model to **sonnet** and reasoning
**effort to low**. Do not pass `effort` on the Agent call: the tool ignores it, and the
frontmatter is the only place it takes effect. Low effort leaves more plain OCR misreads
per article, so the main loop's cross-checks are mandatory: the Greek spot-check and the
REAutor verification by a second agent. A `model` on the Agent call does override the
frontmatter.

**Every fan-out subagent runs on sonnet**, for every article length and subject. Every
`prompts.json` entry carries `"model": "sonnet"`; pass it as the Agent call's `model`,
unchanged. Also for hand-built prompts (e.g. the column-range parts of one long article for
`stitch_parts.py`).

- **sonnet** costs about 60 % of an opus run (batch 2026-10-12, 100 one-column articles).
  Its text was close to opus quality (0–1 errors per column on full scan reads). Its weak
  spot is editorial: it dropped eLexikon CIL refs and valid links as "bogus", and one agent
  left articles partly OCR-only. The prompt template rules and the `qa_audit.py` checks in
  `run_checks.py` target exactly these failure modes, so triage every audit WARN. On
  Greek-heavy articles and Stammtafeln, extend the main loop's Greek spot-check.
- **haiku** proofreads Greek and letter-spaced names too unreliably to publish.

**Never spawn
more than 10 subagents in total for a batch.** Up to 10 articles: one subagent per
article. More than 10: split the articles into at most 10 chunks (round-robin or
contiguous, ~⌈N/10⌉ articles each) and give each subagent its whole chunk to process
sequentially. `build_chunks.py` does the split (balanced by column count) and renders
each chunk's full prompt from `scripts/prompt_template.md` into `prompts.json`. Pass each
entry's `prompt` and `model` unchanged, and improve the template, not the individual prompt.
Give each
subagent the `skel/` working copy, never the `skel_ref/` snapshot: subagents sometimes
edit the skeleton in place. Give each subagent, per article: the skeleton wikitext path, **the
per-column text(s) for its column span** (the primary source to cut from), the by-lemma
text if fetched (cross-check only — tell subagents explicitly not to trust its cut
without verifying against the column text/scan), the column PNG paths, and the article
meta (lemma, BAND, SPALTE_START/END). For each article the subagent writes:

- `<workdir>/out/<lemma>.wikitext` — the complete new page text, and
- `<workdir>/out/<lemma>.notes.json` —
  `{lemma, status: "ok"|"skip"|"needs_columns", reason, end_check: "what the scan shows after the last line", uncertain: ["col 753: Greek accent on …"], fixes: {line_numbers, hyphens, misreads, paragraph_joins}, stammdaten_fix?: {fields, evidence, neighbours}}`.

If an agent reports that it took parts of articles from the OCR text without reading the scan,
resume that agent with SendMessage to finish the reads. Do not spawn a new agent for this,
because the 10-subagent cap includes re-spawns.

**Stammtafeln stay with the main loop.** A subagent is offline and cannot make the decisions
the `re-stammbaum` skill requires. Tell subagents: if the column text or scan shows a
genealogical tree, transcribe the surrounding prose normally, leave the tree out of
`<lemma>.wikitext`, and record it in the notes as
`stammbaum: {columns: [...], printed_under: "<headword on the scan>", points_at_it: "<the sentence that references it>"}`.
The main loop then works `re-stammbaum` for each flagged article, in the same run and
without asking the user (see "Genealogical Stammtafeln").

Subagents die on transient API errors; the output files are the source of truth — re-spawn
for any articles whose files are missing (idempotent, still within the 10-subagent cap):
`run_checks.py` lists them as MISSING; put those titles in a file and run
`build_chunks.py <batch> --only <file>`. Parallel is fine.

## Structural check before saving

Run `stitch_parts.py --batch <batch>` (if parts.json lists any) and `fix_seite_ownline.py <batch>`
first: subagents often leave `{{Seite}}` tags inline, split words at column breaks and drop the
Nachtrag lead-in ":". Then
run `run_checks.py <batch>`. It runs `scripts/check_assembly.py <skel_ref/…> <out/…>` for
**every** article against the clean snapshot. It also audits the `<references />` placement
and lists Stammbaum-flagged articles. Pass an expected plate-line FAIL with `--allow-fail`.
`check_assembly.py` verifies mechanically what a tired eye skips: the REDaten diff is exactly the
KORREKTURSTAND flip, all `{{Seite}}` lines survive byte-identically in order, REAutor and
categories are intact, no `[...]`/BOM/`== RE:` heading remains, and the body length is
plausible for the column count. It targets the `unvollständig`→`unkorrigiert` block by the
flip (so multi-block Nachtrag pages work regardless of block order); when the skeleton had no
`{{Seite}}` lines it instead checks the generated ones are well-formed, strictly ascending,
and match the column span; and it tolerates a Nachtrag `: … zum Art.` lead-in before the
headword. Fix any FAIL before the edit pass; treat WARNs as review pointers.

`run_checks.py` also runs the content audits of `scripts/qa_audit.py`. Run that script
alone to see only those findings. The audits catch what the fan-out got wrong in earlier
batches.

FAIL:
- A bare `|` inside `{{Polytonisch}}`/`{{SperrSchrift}}`. It splits the template; write `{{!}}`.
- Notes without `end_check`. Resume the agent to confirm the article end on the scan.
- An overlapping cut between two batch neighbours (A's tail in B or B's head in A). Two
  agents cut the same text from a mislabeled eLexikon column.

WARN (triage each one):
- A dropped eLexikon `<ref>`. Restore it unless the ref itself is broken; add the Anmerkungen
  block.
- A dropped link or `{{RE siehe}}`. Triage by the bogus classes a–f (see "Keep the
  enrichment"). Restore everything else, and judge it by context, not by whether the target
  exists.
- `,quote'` instead of `‚…‘`.
- An article whose segment is the last one on its column. Confirm that the next column opens
  with a new headword: fetch its text, and add the PNG if the text is unclear. Otherwise
  `SPALTE_END` is too small.

The checks cannot see Greek misreads. Before the edit pass, spot-check on zoomed crops the
Greek of a few articles per chunk, including the ones the notes flag as uncertain.

## Stammdaten fixes (fix, don't skip)

When the scan shows a Stammdaten error — `SPALTE_END` one too far (the article ends flush at a
column break and the next lemma opens the following column; the nightly ReScanner over-counts
exactly this case), `SPALTE_END` too short (text runs on into the next column), a wrong
`VORGÄNGER`/`NACHFOLGER`, or a `{{REAutor}}` that doesn't match the printed signature — **fix it
yourself** as part of the batch. Do not skip the article and do not hand it off to
`re-stammdaten-check`. The rules for *what* is correct come from `../re-stammdaten-check/SKILL.md`
("What to verify against the scan", "REAutor = the EXACT printed signature"); in particular, when
you touch an article re-verify Spalte + V/N + REAutor together.

1. **Subagents report, they don't skip.** They record the fix in their notes as
   `stammdaten_fix: {fields: {FIELD: {old, new}}, evidence, neighbours}` and write `out/` as the
   page will look *after* the fix (corrected REDaten fields, `{{Seite}}` lines of the corrected
   span). If `SPALTE_END` is too short they return `status: "needs_columns"` with the extra
   columns instead of a partial text.
2. `run_checks.py` lists these articles. Such an article FAILs the REDaten-diff check until
   the fix is live — that is expected; don't `--allow-fail` it.
3. `fix_stammdaten.py <batch> --collect` drafts `stammdaten_fixes.json` from the notes. **Verify
   every entry on a scan crop yourself** (fan-out agents sometimes put the current value into
   the "new" slot — the script's `old`-must-match-live guard catches swaps, not wrong readings).
   Add the reciprocal V/N change on the neighbour page when a chain link changes (both outside
   neighbours, as in the stammdaten skill).
4. Dry run, then `--save`. One edit per page, summary
   `Stammdaten am Scan korrigiert: SPALTE_END 2236 → OFF`. For batch lemmas the script then
   refreshes `skel_ref/`, `skel/`, `manifest.json` and `columns.json` from the live page, and
   regenerates the skeleton's pre-generated `{{Seite}}` lines for the new span (a skeleton
   without them stays without them).
5. For `NEEDS_COLUMNS`: `gen_fetch_js.py` now lists the new columns — fetch them, then
   `build_chunks.py <batch> --only <file>` and re-spawn.
6. Re-run `run_checks.py`; the fixed articles now PASS against the refreshed snapshot. Then the
   normal edit pass.

Out of scope for `fix_stammdaten.py`: lemma **moves** (Greek headword, letter case, macrons,
double lemmas) and structural splits (a "zum Namen" header, see `re-split-series-intro`). Do
those with the respective skill in the same session when the scan is unambiguous, and report
them; skip & report only if the scan itself leaves the correct structure ambiguous.

## Edit pass (main session, sequential, pywikibot as THEbotIT)

Edits run as **THEbotIT** through pywikibot (repo venv + `~/.pywikibot/user-config.py`
OAuth — see the stammdaten skill's "Making edits" section). Use `scripts/apply_edits.py <batch>`.
It is a dry run by default: it fetches every live page and reports `WOULD_SAVE` or SKIP. Then
run it with `--save`. It saves only PASS/ALLOWED articles from `check_results.json`, skips
lemmas already `SAVED` on a re-run, and processes each article in **one edit** (never split):

1. `page = pywikibot.Page(site, lemma)`; **guard:** `page.exists()` and the live text still
   equals the `skel_ref/` snapshot — otherwise someone touched it meanwhile: SKIP and
   report.
2. Set `page.text` to the full new text and `page.save(summary=..., minor=False)` with
   summary
   `OCR-Text von elexikon.ch eingefügt und am Scan korrekturgelesen, Korrekturstand: unkorrigiert`.
   pywikibot handles edit conflicts (basetimestamp), `maxlag=5`, and pacing
   (`put_throttle=2`) itself.

## Report

No post-edit re-fetch/verification step — pywikibot confirms each save, and the pre-save
structural check already guarantees the invariants; trust the save results. Just hand the
user a written report — a table
`lemma | columns | fixes (line-nrs/hyphens/misreads) | uncertainties | status` plus the
skipped articles with reasons. List every Stammdaten fix you saved (lemma, field, old → new,
scan evidence) prominently, including neighbour V/N changes.

**Always end the report with the cost per 1000 bytes written.** Run `cost_report.py <batch>` as
the last step and give its `COST PER 1000 BYTES` value, the total and the split by main loop,
subagents and advisor. The value is based on API list prices and on the bytes added to the saved
articles (`out/` minus `skel_ref/`). If the script stops with `no price for <model>`, look up the
list price, add it to `PRICES` in the script and run it again; never estimate the number. If a
batch ran over several sessions, run it once per session with `--session <id>` and add up the
totals before dividing by the bytes.

## Gotchas

- **Never trust the by-lemma cut** (see "eLexikon endpoints" above) — cut from the
  per-column text and scan instead; use by-lemma only as a cross-check when it happens to
  agree.
- **eLexikon lemma key ≠ wikisource lemma** (rare; Greek titles, special chars): if the
  by-lemma URL misses, open the per-column page of `SPALTE_START` — its nav bar links
  "show this Article completely" with eLexikon's own key for the lemma.
- **Article not digitized / empty text** on eLexikon → skip & report.
- **`{{Seite}}` mismatch = probable Stammdaten error** — verify on the scan and fix it via
  `fix_stammdaten.py` (see "Stammdaten fixes"); never bend the OCR text to fit a wrong span.
- **`check_assembly.py` checks Seite-line presence/count/order, not position** — it will
  pass an assembly that moved a `{{Seite|N}}` tag to right before `{{REAutor}}` instead of
  its real mid-body column break (seen in batch4). When proofreading, place each Seite tag
  exactly where the column text/scan shows the break, not wherever is convenient.
- **A printed Stammtafel is not a skip reason** — invoke the `re-stammbaum` skill. It also
  covers the two traps: the tree may belong to the *neighbouring* article (`RE:Makartatos 1`
  carried `RE:Makartatos 2`'s tree), and a plate `{{Seite}}` line makes `check_assembly.py`
  FAIL on "no extra {{Seite templates" by design.
- **In the OCR edit, do not touch** VORGÄNGER/NACHFOLGER, SORTIERUNG, KURZTEXT, maintenance
  categories, or anything else in the skeleton beyond the KORREKTURSTAND flip and the body.
  Scan-verified SPALTE/V/N/REAutor corrections go in the separate Stammdaten edit before it;
  SORTIERUNG, KURZTEXT and maintenance categories stay untouched.
- The state goes to **unkorrigiert** even after a full proofread — wikisource's
  correction workflow needs an independent second reader for *korrigiert*.
