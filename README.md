# 羊毛雷达 Deal Radar

Tracks free credits, free tiers and student deals (AI APIs, cloud hosting, student packs),
and re-checks every offer's official page on a schedule.

- `deals.json` — the deal list (name, what you get, eligibility, how to claim, official URL).
- `check_deals.py` — runs inside an Archil sandbox with the Deal Radar disk mounted at
  `/mnt/archil`. It fetches every official page, flags dead or changed offers, keeps a
  SQLite history (`radar.db`) on the disk and writes `reports/latest.md` + `latest.json`.

Standard library only (Python 3.12).

## 在线页面 · 每天自动复查

👉 **https://wzkzs.github.io/deal-radar/** （手机可直接打开，支持搜索、按"不用绑卡/不需要学生邮箱/只看正常"筛选）

- GitHub Actions 每天 08:00（北京时间）跑一遍 `check_deals.py`，再用 `build_site.py` 生成页面发布到 GitHub Pages。
- 发现新羊毛或失效：[提交 Issue](https://github.com/wzkzs/deal-radar/issues/new/choose)，或直接改 `deals.json` 发 PR。

本地预览：

```bash
RADAR_ROOT=. python check_deals.py   # 复查所有官方页面，写 reports/latest.json
python build_site.py                  # 生成 site/index.html
```
