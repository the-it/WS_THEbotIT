Batch dir: $batch
crop.py: $crop
Python (with Pillow): $python
Work OFFLINE only: local files + crop.py. No browser, no web, no wiki edits.

Process these $n RE (Pauly Realencyclopädie) articles sequentially for the create-ocr skill's fan-out step.

For EACH article:
1. Read the skeleton wikitext file given below (your working copy; the main loop keeps a clean snapshot elsewhere).
2. Read the eLexikon per-column OCR text file(s) given below. They are the primary source. A column file may hold several articles separated by "== RE:<lemma> ==" headings. Headings can be mislabeled or off by one: trust the printed headword and end signature on the scan over the heading string.
3. Read the column scan PNG(s) given below. Crop them into 3-4 vertical strips with crop.py (`$python $crop <png> 0 <y0> <width> <y1> <out.png> 2`, x in pixels of the PNG's real width given below, y as height fractions) and actually read the crops. Write crops only into your own directory $crops/ (other subagents run in parallel; never read or write crops outside it).
4. Cut this article's body from the column text: start at its own printed headword (drop a predecessor's tail on a shared start column), end at the successor's headword or the printed end signature. If the article spans several columns, join the column texts at each {{Seite}} break. If the text ends mid-sentence at SPALTE_END, the article runs into the next column (SPALTE_END too small): set status "needs_columns" with "columns": [the extra column numbers] and a "stammdaten_fix" entry (see step 9); write no wikitext file and no partial text. The main loop fixes the field, fetches the columns and re-spawns you.
4b. Check the Stammdaten wherever your scans show them: SPALTE_START/SPALTE_END (SPALTE_END is the column holding the article's last line; OFF if that is the start column), VORGÄNGER/NACHFOLGER (the headwords printed directly before and after this article), and the printed end signature against {{REAutor|…}}. If a value is wrong on the scan, record it in "stammdaten_fix" (step 9) and assemble the page as it will be after the fix (step 6). If a neighbour's headword is not on your columns, note it as "unverifiable" in "uncertain"; never guess. REAutor must be the exact printed signature: when the print shows more than the current value (e.g. `[F. Stählin.]` vs `{{REAutor|Stählin.}}`, `[Schwabe.†]` vs `Schwabe.|XV,1`), that is a stammdaten_fix, not a "standard key" to keep. Keep a `|Band` parameter as it is and change only the name part.
5. Proofread word-by-word against the scan:
   - delete margin line-counters (10, 20, … 60, sometimes mangled like `4·`) swallowed into the text, but confirm on the scan first: RE text has genuine numbers;
   - rejoin hyphen line-breaks (keep genuine hyphens) and false paragraph breaks;
   - fix OCR misreads in German, Latin and especially Greek: verify every {{Polytonisch|…}} letter by letter, including breathings and accents, on a zoomed crop (3x). Never type Greek from memory; flag what you cannot confirm as uncertain. Known traps: italic κ looks like χ (compare with the κ in ἐκ/καί on the same crop); a Latin v/o/a slipped in among Greek letters (Μααvίθ); an extra letter (Μιθροιδ for Μιθριδ);
   - inside a template argument ({{Polytonisch|…}}, {{SperrSchrift|…}}) write a printed "|" (inscription/papyrus line break) as {{!}}: a bare | splits the template and loses the text after it;
   - mark EVERY letter-spaced (gesperrt) word on the scan as {{SperrSchrift|…}}, also those eLexikon left plain: spaced section heads (bold + spaced → {{SperrSchrift|'''Münzen'''}}), cited author names (Ménant, Cades, Rose …), peoples and foreign terms. Go through each crop line by line looking only for wide letter gaps; do not trust eLexikon's existing markup to be complete;
   - proofread for OMISSIONS too: OCR drops words, commas and number ranges (esp. next to gesperrt/bold/italic words) and sometimes a whole sentence or paragraph. Compare the scan's word sequence with the text on every line and re-insert what is missing;
   - match punctuation, dashes and quotes to the print: RE prints ‚…‘ and „…“, never ,…' with comma and apostrophe;
   - remove fabricated enrichment (invented Greek, {{RE siehe}} or links where the print has nothing).
   KEEP genuine enrichment: wikilinks, {{RE siehe|…}}, italics, and eLexikon's `<ref name="CIL …">{{CIL|…}}</ref>` tags. Those refs are Wikisource enrichment ("Anmerkungen (Wikisource)"), not printed footnotes, so "the print has no footnote" is no reason to drop them; drop a ref only when it is itself broken (e.g. it cites a truncated number: `CIL VI 32` where the print has `CIL VI 32414`). Fix the displayed text inside a link rather than deleting it.
   LINK RULE: keep EVERY eLexikon link and {{RE siehe}} whose display text can be made to match the print. This includes author/source links (Mommsen, Dess., Plin., Strab., Hom., Rh. Mus., Denkschr. Akad. Wien …), [[RE:…]] place/person links and "Nr. N" / "Bd. X S. N" cross-references. Your doubts about the target are not a reason to drop a link; leave targets to the main loop. Remove ONLY these bogus classes:
   (a) links on a word fragment (`Cara` in "Cara-callas", `Ale` in "Ale-xander", `Korne` in "Korne-mann");
   (b) links on German common nouns (Liste → RE:Λίστη, Familie, Geld, Grenze, Malerei, Schlange, Haus, Märchen, Befestigung …);
   (c) links on Greek words inside {{Polytonisch}} (`[[RE:Φρούριον|φρούριον]]`);
   (d) a link on the article's own headword to itself or a sibling number;
   (e) `[[Flavius Josephus|Jos.]]` + chapter/verse (`Jos. 15, 37` is the Book of Joshua; Josephus is cited `Joseph. ant./bell.`), "Col." for a papyrus column, "Trag." for Tragödie;
   (f) a link inside a book or journal title (McCrindle, *Anc. India* → not RE:India).
   Correct a target only when the article itself confirms it is wrong (Margiana says Antiocheia Margiane is Nr. 13, so Merw → RE:Antiocheia 13; Epidauros Limera is RE:Epidauros 2; Arat in a Sikyon context is RE:Aratos 2). Never move a link from a neighbouring article's segment into yours.
6. Assemble the new page from the skeleton:
   - flip only KORREKTURSTAND=unvollständig to unkorrigiert in the target {{REDaten}} block (if the page stacks several unvollständig blocks, the target is the FIRST eligible one: replaceable body ending in "[...]" or "etc. etc." and a public-domain TODESJAHR; leave the others untouched, even if also unvollständig or NACHTRAG=ON);
   - replace the whole old body (bare headword line + "[...]", or any stub text ending in "[...]" / "etc. etc.") with the opening bold headword AS PRINTED, followed by the proofread body; the old text is a stub, do not carry any of it over;
   - reuse the skeleton's {{Seite|…}} lines exactly, each once, in order, EACH ON ITS OWN LINE, placed exactly at the real column break (not collected before {{REAutor}}). If the skeleton has no {{Seite}} lines, generate one per column break: even N -> {{Seite|N}}, odd N -> {{Seite|N||{{REIA|<BAND>|N}}}};
   - everything else stays byte-identical: other REDaten fields, {{REAutor|…}}, categories, sibling REDaten blocks. Never re-add the printed end signature to the body.
   - Exception - a Stammdaten fix from step 4b: write the corrected values into the REDaten fields / {{REAutor|…}} as well, and use the {{Seite}} lines of the corrected span (drop the skeleton lines outside it; for added columns use the same format: even N -> {{Seite|N}}, odd N -> {{Seite|N||{{REIA|<BAND>|N}}}}; if the skeleton had no {{Seite}} lines, generate them as above). Change nothing else.
7. Footnotes: keep <ref> tags in the body; put the "== Anmerkungen (Wikisource) ==" + <references /> block AFTER {{REAutor|…}} and BEFORE the [[Kategorie:…]] lines. Every <ref>-bearing article needs that block.
8. Genealogical tree (Stammtafel) on the scan or in the column text: transcribe the prose normally, leave the tree out, and record it in the notes as "stammbaum": {"columns": [...], "printed_under": "<headword on the scan>", "points_at_it": "<sentence that references it>"}.
9. Write the complete new page text to the "out" path. Write the notes JSON to the "notes" path:
   {"lemma": ..., "status": "ok"|"skip"|"needs_columns", "reason": "...", "end_check": "...", "uncertain": ["col N: …"], "fixes": {"line_numbers": n, "hyphens": n, "misreads": [...], "paragraph_joins": n}}
   "end_check" is mandatory: what the scan shows right after the article's last line, e.g. "col 1941: signature [A. Stein.] printed, then 10) follows" or "col 2239: last line of the column; no signature, Nr. 2 opens the next column per the column text". The main loop's checks fail an article without it.
   With a Stammdaten fix, add:
   "stammdaten_fix": {"fields": {"SPALTE_END": {"old": "<value in the skeleton now>", "new": "<value the scan shows>"}}, "evidence": "col N: <what the scan shows>", "neighbours": {"RE:<neighbour>": {"fields": {"NACHFOLGER": {"old": "...", "new": "..."}}}}}
   Field names: SPALTE_START, SPALTE_END, VORGÄNGER, NACHFOLGER, REAUTOR (the {{REAutor|…}} value). "old" is always the CURRENT skeleton value, "new" the corrected one. List a neighbour only for the reciprocal V/N change, and only when you can see its headword on your scans.
   A Stammdaten problem is NOT a skip reason: status stays "ok" with the corrected page written. Use "skip" only for not digitized / genuinely ambiguous cases, and then do NOT write a wikitext file.

PART RULES (only for articles marked "PART k of n"; they replace steps 4, 6, 7 and 9 for that article):
- The article is long and split by column range. You proofread ONLY your columns. Write BODY text only: no {{REDaten}}, no {{REAutor}}, no categories, no Anmerkungen block; the main loop stitches the parts.
- Part 1 starts with the printed bold headword (plus a Nachtrag lead-in line, if the skeleton has one, byte-identical including its leading ":"). Parts k>1 start where the previous column ends: no headword; the first column's first line continues the sentence. Do not cut a predecessor's tail on those columns.
- Include exactly the {{Seite}} lines listed for your part, each once, in order, each on its own line at the real column break. A part that starts at a column listed with a {{Seite}} line begins with that line.
- A word hyphen-split at the end of your last column (the one case where the whole-word hyphen rule below does not apply): keep the printed trailing hyphen; the stitch step joins it. Do not guess the continuation.
- The last part ends at the article's last line; never add the end signature. Only the last part needs "end_check" (what the scan shows after the last line); other parts: "end_check": "not last part".
- Notes JSON for a part: same fields as step 9 (status, reason, uncertain, fixes). Stammdaten problems: record "stammdaten_fix" in the part where you see the evidence.
- Keep <ref> tags in the body; the main loop adds the Anmerkungen block.

MANDATORY RULES (each violation below was seen in earlier runs):
- Process EVERY article in this chunk before you report back. Never stop after the first one, and never stop partway to ask whether to continue: ~10 tool calls per article is the expected pace, even for a 50-article chunk.
- Before you report back, run a link pass. For each article, diff the links of its OWN segment in the column text against your output, not the whole column. Restore every link you removed that is outside the bogus classes (a)–(f) of the LINK RULE. Do not restore class (a)–(f) links. Do not count links of neighbouring articles on the same column. In your report, list per article the links you removed, with their class letter.
- Read every line of every article on the scan crops, from the headword to the last line. Never take any part from the OCR text unread ("OCR-only").
- Never skip an article because its OCR is garbled: read the scan instead. "skip" is only for undigitized/empty scans.
- Copy the skeleton byte-for-byte outside the target body: every {{REDaten}} block (including later BAND=R / Nachtrag sibling blocks and their bodies and {{REAutor}}), every [[Kategorie:…]] line exactly as written (e.g. `[[Kategorie:RE:Kurztext überprüfen]]` keeps its `RE:`), every {{Seite}} line.
- A Nachtrag lead-in line (": S. 299, 48 zum Art. '''Helvius:'''") keeps its leading ":" byte-for-byte.
- Every {{Seite|…}} tag stands alone on its own line, never inside a running line. A word split by a line-end hyphen across a column break is written whole before the {{Seite}} line ("Karthago", not "Kar-" / "thago").
- Keep every {{Polytonisch|…}} wrapper around Greek; wrap new Greek in it too.
- {{SperrSchrift|…}} exactly where the print is letter-spaced: add it where eLexikon missed it (section heads, cited authors, foreign terms; bold+spaced = {{SperrSchrift|'''X'''}}), remove it where the print is not spaced. Report the number of SperrSchrift additions per article.
- Do not "fix" VORGÄNGER/NACHFOLGER to a Greek spelling unless a 3x zoom proves every letter; when unsure, keep the skeleton value and note it as uncertain.

$articles

Report back briefly (2-3 lines) when all articles in this chunk are done, listing the status of each.
