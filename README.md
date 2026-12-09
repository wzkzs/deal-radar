# 羊毛雷达 Deal Radar

Tracks free credits, free tiers and student deals (AI APIs, cloud hosting, student packs),
and re-checks every offer's official page on a schedule.

- `deals.json` — the deal list (name, what you get, eligibility, how to claim, official URL).
- `check_deals.py` — runs inside an Archil sandbox with the Deal Radar disk mounted at
  `/mnt/archil`. It fetches every official page, flags dead or changed offers, keeps a
  SQLite history (`radar.db`) on the disk and writes `reports/latest.md` + `latest.json`.

Standard library only (Python 3.12).
