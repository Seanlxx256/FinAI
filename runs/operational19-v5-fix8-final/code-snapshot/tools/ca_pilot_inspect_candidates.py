import html
import json
import re
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data/ca-pilot-candidates-20261215.json"
UA = "CA-Evidence-Research/0.1 (research@finai.example)"

class TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0
    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style"):
            self.skip += 1
    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style") and self.skip:
            self.skip -= 1
    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)
    def text(self):
        return re.sub(r"\s+", " ", html.unescape(" ".join(self.parts))).strip()

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    last = None
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read(8_000_000)
        except Exception as e:
            last = e
            time.sleep(1 + i)
    raise last

def text_of(url):
    p = TextParser()
    p.feed(fetch(url).decode("utf-8", "replace"))
    return p.text()

def snippet(text, rx, width=280):
    m = re.search(rx, text, re.I)
    if not m:
        return None
    return text[max(0, m.start() - width):m.end() + width]

rows = json.loads(DATA.read_text(encoding="utf-8"))["candidates"]
wanted = {"COKE", "HBIA", "PRG", "OPY", "FDX", "FDXF", "ILMN", "HON", "LBTYA", "ADVB", "AXM", "FLEX", "FTLF", "LMED", "YOSH", "GLAI", "CSPI", "NRIM"}
for row in rows:
    if row["ticker"] not in wanted:
        continue
    print("=" * 40)
    print(row["action_type"], row["subtype"], row["ticker"], row["announcement_date"], row["filing_url"])
    try:
        text = text_of(row["filing_url"])
    except Exception as exc:
        print("FETCH_ERROR", type(exc).__name__, str(exc)[:150])
        continue
    print("LEN", len(text))
    for label, rx in (
        ("SPLIT", r"(?:reverse|forward)?\s*(?:stock|share)\s+split"),
        ("BUYBACK", r"(?:repurchase|buyback|tender offer)"),
        ("SPIN", r"(?:spin[- ]?off|separation|demerger)"),
        ("DATE", r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},\s+20\d\d"),
    ):
        s = snippet(text, rx)
        if s:
            print(label, repr(s[:600]))
    time.sleep(0.2)
