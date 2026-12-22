"""Shared helpers of the ksch-candidates skill."""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "THEbotIT-ksch-research"
API = "https://de.wikisource.org/w/api.php"
XR = {"A": (0, 921), "B": (921, 1842), "C": (1842, 2763), "D": (2763, 3685)}  # column x ranges on a 3685 px spread


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)


def scan_page(col: int) -> int:
    """elexikon spread number P (P % 4 == 1) whose 4 columns P-2..P+1 contain col."""
    return next(p for p in range(col - 1, col + 3) if p % 4 == 1)


def scan_name(band: str, col: int) -> tuple[str, str]:
    """(file name, position A-D of the column on the spread)."""
    p = scan_page(col)
    return f"{band.replace(' ', '')}_{p}.png", "ABCD"[col - (p - 2)]


def fetch_texts(titles, cache: dict, sleep=2.0):
    """Fill cache[lemma] = wikitext for the given lemmas (without 'RE:'), 50 per request, 429-safe."""
    need = [t for t in titles if t not in cache]
    for i in range(0, len(need), 50):
        q = urllib.parse.urlencode({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                                    "format": "json", "formatversion": "2",
                                    "titles": "|".join("RE:" + t for t in need[i:i + 50])})
        req = urllib.request.Request(API + "?" + q, headers={"User-Agent": UA})
        for wait in (5, 15, 30, 60, 120):
            try:
                pages = json.loads(urllib.request.urlopen(req, timeout=60).read())["query"]["pages"]
                break
            except urllib.error.HTTPError as err:
                if err.code != 429:
                    raise
                time.sleep(wait)
        else:
            raise SystemExit("HTTP 429 persists")
        for p in pages:
            if "revisions" in p:
                cache[p["title"][3:]] = p["revisions"][0]["slots"]["main"]["content"]
        time.sleep(sleep)


def band_block(text: str, band: str):
    """(header, body, whole block) of the REDaten block with BAND == band, else None."""
    for blk in re.split(r"(?=\{\{REDaten)", text or ""):
        m = re.search(r"\|BAND=([^\n|]*)", blk)
        if m and m.group(1).strip() == band:
            head, _, rest = blk.partition("}}")
            return head, rest.split("{{REAutor")[0], blk
    return None


def clean(b: str) -> str:
    """Wikitext body -> approximate printed text (for length estimates)."""
    b = re.sub(r"\[\[Kategorie:[^\]]*\]\]", "", b)
    b = re.sub(r"\{\{(?:SperrSchrift|Polytonisch)\|([^{}]*)\}\}", r"\1", b)
    b = re.sub(r"\{\{RE siehe\|[^|}]*\|([^{}]*)\}\}", r"\1", b)
    b = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", b)
    b = re.sub(r"\[\[([^\]]*)\]\]", r"\1", b)
    b = b.replace("'''", "").replace("''", "")
    return re.sub(r"\s+", " ", b).strip()
