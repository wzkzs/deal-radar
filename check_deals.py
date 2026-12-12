"""Runs INSIDE an Archil serverless exec, with the Deal Radar disk mounted at /mnt/archil.

Re-checks every deal's official page, records the result in a SQLite history
database that lives on the disk, and writes a JSON + Markdown report next to it.
Standard library only, so it runs in a plain python:3.12-slim image.
"""
import concurrent.futures as cf
import datetime as dt
import html.parser
import json
import os
import re
import sqlite3
import urllib.parse
import urllib.request

ROOT = os.environ.get("RADAR_ROOT", "/mnt/archil")
UA = "Mozilla/5.0 (DealRadar; +https://github.com/wzkzs/deal-radar)"
# Words that usually mean an offer is gone.
DEAD_WORDS = re.compile(
    r"(no longer available|has ended|program (has )?ended|discontinued|deprecated|"
    r"retired|sunset|offer expired|not accepting|waitlist closed)",
    re.I,
)

# Elements whose text a reader never sees as page content: markup, scripts, chrome.
SKIP_TAGS = {"script", "style", "noscript", "nav", "footer", "header", "template", "svg"}
# Elements that visually start a new line, so words on either side are not fused.
BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6",
    "section", "article", "aside", "blockquote", "table", "ul", "ol", "main", "dt", "dd",
}

# A dead phrase only counts when one of the deal's own keywords sits this close to it.
CONTEXT_WINDOW = 120
SNIPPET_PAD = 60
MAX_HITS = 5

# Words that appear in most deal names, so they cannot tell one deal from another.
GENERIC_WORDS = {
    "free", "freebie", "plan", "plans", "trial", "api", "key", "keys", "credit",
    "credits", "tier", "tiers", "model", "models", "allocation", "quota", "new",
    "user", "users", "student", "students", "permanently", "playground", "pricing",
    "page", "offer", "deal", "program", "and", "the", "for", "with", "from", "tokens",
    "monthly", "inference", "via", "plus", "com", "net", "org", "io", "www",
}
# Host labels that say nothing about which product the page belongs to.
GENERIC_HOSTS = {
    "www", "www2", "com", "org", "net", "io", "co", "dev", "ai", "app", "docs",
    "developers", "developer", "console", "help", "learn", "platform", "build",
    "support", "reference", "pricing", "site", "web", "cn", "tech",
}


class _TextExtractor(html.parser.HTMLParser):
    """Collects the text a reader would see, dropping tags and skipped elements."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip_depth += 1
        elif tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag in BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data):
        if self._skip_depth == 0:
            self.parts.append(data)


def visible_text(markup):
    """Visible words of an HTML page: no markup, scripts, styles or nav/footer chrome."""
    parser = _TextExtractor()
    parser.feed(markup)
    parser.close()
    return re.sub(r"\s+", " ", "".join(parser.parts)).strip()


def deal_keywords(deal):
    """Distinctive words naming this deal, taken from its name, provider and URL host."""
    sources = [deal.get("name") or "", deal.get("provider") or ""]
    words = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", " ".join(sources).lower())
    host = urllib.parse.urlsplit(deal.get("official_url") or "").hostname or ""
    host_words = [part for part in host.lower().split(".") if part not in GENERIC_HOSTS]
    keywords = []
    for word in words + host_words:
        minimum = 2 if re.fullmatch(r"[\u4e00-\u9fff]+", word) else 3
        if word.isdigit() or word in GENERIC_WORDS or word in keywords:
            continue
        if len(word) >= minimum:
            keywords.append(word)
    return keywords or ["free", "trial", "offer", "credit"]


def _keyword_pattern(keywords):
    parts = []
    for keyword in keywords:
        if re.search(r"[a-z0-9]", keyword):
            parts.append(r"(?<![a-z0-9])" + re.escape(keyword) + r"(?![a-z0-9])")
        else:
            parts.append(re.escape(keyword))
    return re.compile("|".join(parts), re.I)


def _snippet(text, start, end):
    low = max(0, start - SNIPPET_PAD)
    high = min(len(text), end + SNIPPET_PAD)
    body = re.sub(r"\s+", " ", text[low:high]).strip()
    return ("…" if low else "") + body + ("…" if high < len(text) else "")


def find_dead_hits(text, keywords, limit=MAX_HITS):
    """Dead phrases that sit within CONTEXT_WINDOW chars of one of the deal's keywords.

    Returns (words, snippet): the lowercased dead phrases in page order and the
    context around the first one, so a report can show why it fired.
    """
    anchor = _keyword_pattern(keywords)
    words, snippet = [], ""
    for match in DEAD_WORDS.finditer(text):
        window = text[max(0, match.start() - CONTEXT_WINDOW):match.end() + CONTEXT_WINDOW]
        if not anchor.search(window):
            continue
        word = re.sub(r"\s+", " ", match.group(0)).lower()
        if word not in words:
            words.append(word)
        if not snippet:
            snippet = _snippet(text, match.start(), match.end())
        if len(words) >= limit:
            break
    return words, snippet


def analyze(deal, markup):
    """Dead-word verdict for one page: (dead_words, dead_context)."""
    return find_dead_hits(visible_text(markup), deal_keywords(deal))


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(400_000).decode("utf-8", "ignore")
            return r.status, r.geturl(), body, None
    except urllib.error.HTTPError as e:
        return e.code, url, "", None
    except Exception as e:  # DNS, TLS, timeout
        return None, url, "", f"{type(e).__name__}: {e}"[:200]


def check(deal, fetch_page=None):
    url = deal.get("official_url")
    if not url:
        return {
            "id": deal["id"],
            "health": "no_url",
            "http_status": None,
            "final_url": None,
            "dead_words": [],
            "dead_context": "",
            "error": None,
        }
    status, final_url, body, err = (fetch_page or fetch)(url)
    hits, dead_context = analyze(deal, body) if body else ([], "")
    if err or status is None:
        health = "unreachable"
    elif status >= 400 and status not in (401, 403, 429):
        health = "broken"
    elif status in (401, 403, 429):
        health = "blocked_bot"  # page exists but refuses scripts: needs a human look
    elif hits:
        health = "warning"
    else:
        health = "ok"
    return {
        "id": deal["id"],
        "health": health,
        "http_status": status,
        "final_url": final_url,
        "dead_words": hits,
        "dead_context": dead_context,
        "error": err,
    }


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    deals_path = os.environ.get("DEALS_FILE") or (
        f"{ROOT}/data/deals.json" if os.path.exists(f"{ROOT}/data/deals.json") else f"{ROOT}/deals.json"
    )
    deals = json.load(open(deals_path, encoding="utf-8"))["deals"]
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        results = list(ex.map(check, deals))
    by_id = {d["id"]: d for d in deals}

    db = sqlite3.connect(f"{ROOT}/radar.db")
    db.execute(
        """CREATE TABLE IF NOT EXISTS checks(
             run_at TEXT, deal_id TEXT, health TEXT, http_status INTEGER,
             final_url TEXT, dead_words TEXT, error TEXT)"""
    )
    prev = dict(
        db.execute(
            "SELECT deal_id, health FROM checks WHERE run_at=(SELECT MAX(run_at) FROM checks)"
        ).fetchall()
    )
    db.executemany(
        "INSERT INTO checks VALUES(?,?,?,?,?,?,?)",
        [
            (now, r["id"], r["health"], r.get("http_status"), r.get("final_url"),
             ",".join(r.get("dead_words") or []), r.get("error"))
            for r in results
        ],
    )
    db.commit()
    db.close()

    changes = [
        {"id": r["id"], "from": prev[r["id"]], "to": r["health"]}
        for r in results
        if r["id"] in prev and prev[r["id"]] != r["health"]
    ]
    counts = {}
    for r in results:
        counts[r["health"]] = counts.get(r["health"], 0) + 1

    report = {"run_at": now, "counts": counts, "changes": changes, "results": results}
    os.makedirs(f"{ROOT}/reports", exist_ok=True)
    json.dump(report, open(f"{ROOT}/reports/latest.json", "w"), indent=1, ensure_ascii=False)
    stamp = now.replace(":", "").replace("-", "")
    json.dump(report, open(f"{ROOT}/reports/{stamp}.json", "w"), ensure_ascii=False)

    icon = {"ok": "✅", "warning": "⚠️", "blocked_bot": "🔒", "broken": "❌", "unreachable": "❌", "no_url": "❔"}
    lines = [f"# Deal Radar report — {now}", "",
             "Counts: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())), ""]
    if changes:
        lines += ["## Changed since last run", ""]
        lines += [f"- {by_id[c['id']]['name']}: {c['from']} → {c['to']}" for c in changes]
        lines += [""]
    lines += ["| | Deal | What you get | Page |", "|---|---|---|---|"]
    for r in results:
        d = by_id[r["id"]]
        lines.append(f"| {icon.get(r['health'], '?')} | {d['name']} | "
                     f"{(d.get('what_you_get') or '')[:90]} | {d.get('official_url') or ''} |")
    open(f"{ROOT}/reports/latest.md", "w").write("\n".join(lines) + "\n")
    print(json.dumps({"run_at": now, "counts": counts, "changes": len(changes)}))


if __name__ == "__main__":
    main()
