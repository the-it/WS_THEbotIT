"""Shared helpers for the create-ocr batch scripts.

Batch directory layout (every script takes the batch dir as first argument):

    <batch>/titles.txt            worklist titles, one per line
    <batch>/all_wikitext.json     fetch_wikitext.py output {title: wikitext}
    <batch>/all_meta.json         fetch_wikitext.py output
    <batch>/selected.json         select_candidates.py / legal_guard.py
    <batch>/skipped.json          every skip with its reason (appended by each stage)
    <batch>/manifest.json         build_manifest.py
    <batch>/skel_ref/<f>.wikitext clean skeleton snapshot (never handed to subagents)
    <batch>/skel/<f>.wikitext     subagent working copy of the skeleton
    <batch>/fetch_js/*.js         gen_fetch_js.py (paste into browser_evaluate)
    <batch>/coltext/<BAND>_<col:04d>.txt   save_coltexts.py
    <batch>/scans/<BAND>_<col:04d>.png     decode_b64_files.py
    <batch>/chunks/chunk_NN.json, prompts.json   build_chunks.py
    <batch>/out/<f>.wikitext, <f>.notes.json      subagent output
    <batch>/check_results.json    run_checks.py
    <batch>/stammdaten_fixes.json, stammdaten_results.json   fix_stammdaten.py
    <batch>/edit_results.json     apply_edits.py
"""
import datetime
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_assembly import redaten_blocks, target_block  # noqa: F401

WIKISOURCE_API = "https://de.wikisource.org/w/api.php"
USER_AGENT = "THEbotIT-create-ocr/1.0 (https://de.wikisource.org/wiki/Benutzer:THEbotIT)"
EDIT_SUMMARY = ("OCR-Text von elexikon.ch eingefügt und am Scan korrekturgelesen, "
                "Korrekturstand: unkorrigiert")
BODY_END_MARKERS = ("[...]", "etc. etc.")
SEITE_RE = re.compile(r"\{\{Seite\|[^{}\n]*(?:\{\{[^{}\n]*\}\}[^{}\n]*)*\}\}")


def fname(lemma: str) -> str:
    """File stem for a lemma: 'RE:Foo 2' -> 'RE_Foo 2'. Keeps non-ASCII (no collisions)."""
    return lemma.replace("/", "_").replace(":", "_")


def col_key(band: str, col: int) -> str:
    """Local file stem for one printed column: 'VII A,1', 752 -> 'VII A,1_0752'."""
    return f"{band}_{int(col):04d}"


def scan_dir_letter(band: str) -> str:
    """eLexikon scan sub-directory: 'S' for Supplements, half-band letter, else '_'."""
    if band.startswith("S "):
        return "S"
    m = re.match(r"^[IVXL]+ ([A-Z]),", band)
    return m.group(1) if m else "_"


def span_of(start, end) -> int:
    """Column span from raw SPALTE_START/SPALTE_END values (raises ValueError)."""
    s = int(str(start).strip())
    e = str(end or "").strip()
    return 1 if e in ("", "OFF") else int(e) - s + 1


def load_json(path, default=None):
    if default is not None and not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, str):  # browser_evaluate filename: output can be re-quoted JSON
        data = json.loads(data)
    return data


def save_json(path, data) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def add_skips(batch: str, stage: str, skips) -> None:
    """Append [(title, reason), ...] to <batch>/skipped.json, tagged with the stage."""
    path = os.path.join(batch, "skipped.json")
    existing = load_json(path, default=[])
    existing.extend({"title": t, "stage": stage, "reason": r} for t, r in skips)
    save_json(path, existing)


def field(block_lines, name):
    """Value of |NAME=... inside a REDaten block (list of lines), or None."""
    prefix = f"|{name}="
    for line in block_lines:
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return None


_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
_AUTHORS = None


def _repo_modules():
    """The bot's own REDaten/REAutor/author classes, so the guards use the rules of
    service.ws_re (public_domain.YEARS_AFTER_DEATH/BIRTH, Author.year_public_domain,
    Article.common_free) and cannot drift from them."""
    global _AUTHORS
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from service.ws_re.register.authors import Authors
    from service.ws_re.template.article import Article
    if _AUTHORS is None:
        _AUTHORS = Authors()
    return Article, _AUTHORS


def block_article(lines, block_start: int, autor_line: int):
    """Parse one REDaten block (through its {{REAutor}} line) with the bot's Article class."""
    article_cls, _ = _repo_modules()
    return article_cls.from_text("\n".join(lines[block_start:autor_line + 1]))


def todesjahr_free(article) -> str:
    """'' if the REDaten values allow publishing, else a reason. Uses Article.common_free:
    TODESJAHR <= year - 71, GEBURTSJAHR <= year - 151 (set by COPDTask for authors with a
    birth year only), "?" = unknown life dates => protected; KEINE_SCHÖPFUNGSHÖHE=ON => free."""
    if article.common_free:
        return ""
    return (f"not yet public domain per REDaten (TODESJAHR={article['TODESJAHR'].value!r}, "
            f"GEBURTSJAHR={article['GEBURTSJAHR'].value!r})")


def author_years_free(article) -> bool:
    """True if the block's {{REAutor}} is provably free: OFF (no author), or every mapped registry
    author has year_public_domain <= current year (death + 71, else birth + 151, else 2100)."""
    _, authors = _repo_modules()
    reauthor = article.author
    if reauthor.short_string.strip() == "OFF":
        return True
    found = authors.get_author_by_mapping(reauthor.short_string, article["BAND"].value)
    return bool(found) and all(a.year_public_domain <= datetime.date.today().year for a in found)


def target_info(text: str):
    """Locate the target unvollständig block. Returns dict or raises ValueError(reason).

    Several unvollständig blocks (Nachtrag/multi-band pages) are fine: the target is the
    FIRST one that is eligible: replaceable body (see body_is_pristine), parsable SPALTE span
    and a public-domain TODESJAHR. A later block is taken when an earlier one is ineligible
    (e.g. author not yet free). NACHTRAG=ON blocks are eligible. The choice is deterministic,
    so skeleton and live page agree.
    """
    lines = text.splitlines()
    blocks = [(s, e) for s, e in redaten_blocks(lines)
              if "|KORREKTURSTAND=unvollständig" in (x.strip() for x in lines[s:e + 1])]
    if not blocks:
        raise ValueError("no unvollständig block")
    first_reason = ""
    for start, end in blocks:
        block = lines[start:end + 1]
        autor = next((i for i in range(end + 1, len(lines)) if "{{REAutor|" in lines[i]), None)
        if autor is None:
            first_reason = first_reason or "no {{REAutor}} after target block"
            continue
        try:
            reason = todesjahr_free(block_article(lines, start, autor))
        except Exception as exc:  # unparsable REDaten: not eligible
            reason = f"REDaten not parsable by Article ({exc})"
        reason = reason or body_is_pristine(lines[end + 1:autor])
        if not reason:
            try:
                if span_of(field(block, "SPALTE_START"), field(block, "SPALTE_END")) < 1:
                    reason = "bad span"
            except (TypeError, ValueError):
                reason = "bad SPALTE"
        if reason:
            first_reason = first_reason or reason
            continue
        break
    else:
        raise ValueError(first_reason if len(blocks) == 1 else
                         f"{len(blocks)} unvollständig blocks, none eligible ({first_reason})")
    return {
        "lines": lines,
        "ordinal": [s for s, _ in redaten_blocks(lines)].index(start),  # nth REDaten block on page
        "block_start": start,  # index of the "{{REDaten" line
        "body_start": end + 1,  # first line after the block's closing "}}"
        "autor_line": autor,  # index of the block's {{REAutor}} line
        "block": block,
        "body": lines[end + 1:autor],
        "band": field(block, "BAND"),
        "spalte_start": field(block, "SPALTE_START"),
        "spalte_end": field(block, "SPALTE_END"),
        "nachtrag": field(block, "NACHTRAG"),
        "todesjahr": field(block, "TODESJAHR"),
    }


def body_is_pristine(body_lines) -> str:
    """'' if the body may be replaced, else a reason string.

    Replaceable: empty; or its last line (ignoring {{Seite}} lines) ends in a stub marker
    ("[...]" or "etc. etc.") with nothing after it, whatever text precedes it. A trailing
    comment or any other line after the marker makes the body non-replaceable.
    """
    lines = [x.strip() for x in body_lines if x.strip() and not SEITE_RE.fullmatch(x.strip())]
    if not lines:
        return ""  # empty body (e.g. RE:Rufinus 39), or only {{Seite}} lines: nothing started
    if lines[-1].endswith(BODY_END_MARKERS):
        return ""
    return f"body does not end in [...] or 'etc. etc.': {lines[-1][-60:]!r}"
