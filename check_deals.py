"""Runs INSIDE an Archil serverless exec, with the Deal Radar disk mounted at /mnt/archil.

Re-checks every deal's official page, records the result in a SQLite history
database that lives on the disk, and writes a JSON + Markdown report next to it.
Standard library only, so it runs in a plain python:3.12-slim image.
"""
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import sqlite3
import urllib.request

ROOT = os.environ.get("RADAR_ROOT", "/mnt/archil")
UA = "Mozilla/5.0 (DealRadar; +https://github.com/wzkzs/deal-radar)"
# Words that usually mean an offer is gone.
DEAD_WORDS = re.compile(
    r"(no longer available|has ended|program (has )?ended|discontinued|deprecated|"
    r"retired|sunset|offer expired|not accepting|waitlist closed)",
    re.I,
)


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


def check(deal):
    url = deal.get("official_url")
    if not url:
        return {"id": deal["id"], "health": "no_url"}
    status, final_url, body, err = fetch(url)
    hits = sorted(set(m.group(0).lower() for m in DEAD_WORDS.finditer(body)))[:5]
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
        "error": err,
    }


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    deals = json.load(open(f"{ROOT}/data/deals.json"))["deals"]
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
