"""Builds the public 羊毛雷达 page: one self-contained site/index.html.

Reads deals.json and, when present, reports/latest.json from the last checker run,
and writes a static page (search, category and eligibility filters, live status
from the last check, times in Beijing time). Standard library only.

    python build_site.py [--root .] [--out site]
"""
import argparse
import datetime as dt
import html
import json
import os

REPO_URL = "https://github.com/wzkzs/deal-radar"
BEIJING = dt.timezone(dt.timedelta(hours=8))

CATEGORY_LABELS = {
    "ai_llm": "AI 大模型 API",
    "cloud_hosting": "云主机 / 托管",
    "student": "学生福利",
}
HEALTH_LABELS = {
    "ok": ("✅", "页面正常"),
    "warning": ("⚠️", "疑似已结束"),
    "blocked_bot": ("🔒", "需人工确认"),
    "broken": ("❌", "页面失效"),
    "unreachable": ("❌", "无法访问"),
    "no_url": ("❔", "无官方链接"),
    "unchecked": ("·", "尚未检查"),
}


def beijing_time(iso):
    """'2026-12-12T00:00:00+00:00' -> '2026-12-12 08:00 北京时间'; '' when absent."""
    if not iso:
        return ""
    try:
        when = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return iso
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return when.astimezone(BEIJING).strftime("%Y-%m-%d %H:%M 北京时间")


def load(root):
    deals_path = os.path.join(root, "deals.json")
    if not os.path.exists(deals_path):
        deals_path = os.path.join(root, "data", "deals.json")
    with open(deals_path, encoding="utf-8") as f:
        data = json.load(f)
    report = None
    report_path = os.path.join(root, "reports", "latest.json")
    if os.path.exists(report_path):
        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)
    return data, report


def rows(data, report):
    """One flat record per deal, joined with its latest check result."""
    results = {r["id"]: r for r in (report or {}).get("results", [])}
    out = []
    for deal in data["deals"]:
        elig = deal.get("eligibility") or {}
        result = results.get(deal["id"], {})
        health = result.get("health", "unchecked")
        out.append({
            "id": deal["id"],
            "name": deal.get("name", ""),
            "category": deal.get("category", ""),
            "category_label": CATEGORY_LABELS.get(deal.get("category"), deal.get("category", "")),
            "what": deal.get("what_you_get", ""),
            "who": elig.get("summary", ""),
            "card": elig.get("credit_card_required"),
            "student": elig.get("student_email_required"),
            "china": elig.get("china_mainland"),
            "claim": deal.get("how_to_claim", ""),
            "notes": deal.get("notes", ""),
            "url": deal.get("official_url") or "",
            "verified": (deal.get("verified") or {}).get("date", ""),
            "health": health,
            "health_icon": HEALTH_LABELS.get(health, ("?", health))[0],
            "health_label": HEALTH_LABELS.get(health, ("?", health))[1],
            "evidence": result.get("dead_context", ""),
        })
    return out


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>羊毛雷达 · 免费 AI 额度 / 云主机 / 学生福利</title>
<meta name="description" content="__COUNT__ 个免费 AI API 额度、免费云主机和学生福利，每天自动复查官方页面是否还有效。">
<style>
:root{--bg:#fafaf7;--fg:#1d1d1b;--mut:#6b6b66;--line:#e4e3dc;--acc:#c2410c;--card:#fff}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--fg:#ecebe6;--mut:#9a9992;--line:#2c2c29;--acc:#fb923c;--card:#1c1c1a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"PingFang SC","Microsoft YaHei",system-ui,sans-serif}
main{max-width:900px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:28px;margin:0 0 4px}.sub{color:var(--mut);margin:0 0 20px}
.stats{display:flex;gap:16px;flex-wrap:wrap;color:var(--mut);font-size:13px;margin-bottom:16px}
.bar{position:sticky;top:0;background:var(--bg);padding:10px 0;z-index:1;border-bottom:1px solid var(--line)}
input[type=search]{width:100%;padding:10px 12px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--fg);font-size:15px}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.chip{border:1px solid var(--line);background:var(--card);color:var(--fg);border-radius:999px;padding:4px 12px;font-size:13px;cursor:pointer}
.chip.on{border-color:var(--acc);color:var(--acc)}
.deal{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-top:12px}
.deal h2{font-size:17px;margin:0 0 4px}.tag{font-size:12px;color:var(--mut);margin-right:8px}
.what{margin:6px 0}.meta{font-size:13px;color:var(--mut)}
.badges span{display:inline-block;font-size:12px;border:1px solid var(--line);border-radius:6px;padding:0 6px;margin:4px 6px 0 0}
details{margin-top:6px;font-size:14px}summary{cursor:pointer;color:var(--acc)}
a{color:var(--acc)}.ev{font-size:12px;color:var(--mut);border-left:3px solid var(--line);padding-left:8px;margin-top:6px}
footer{margin-top:40px;color:var(--mut);font-size:13px}
.empty{color:var(--mut);padding:24px 0;text-align:center}
</style>
</head>
<body>
<main>
<h1>🐑 羊毛雷达</h1>
<p class="sub">__COUNT__ 个免费 AI API 额度、免费云主机和学生福利。每天自动打开官方页面复查，失效的会标出来。</p>
<div class="stats">
<span>上次自动检查：__CHECKED__</span>
<span>✅ 正常 __OK__</span><span>⚠️ 疑似结束 __WARN__</span><span>🔒/❌ 需确认 __BAD__</span>
</div>
<div class="bar">
<input id="q" type="search" placeholder="搜索：gpu、学生、deepseek、vps…" autocomplete="off">
<div class="chips" id="chips">
<button class="chip on" data-cat="">全部</button>
__CAT_CHIPS__
<button class="chip" data-flag="nocard">不用绑卡</button>
<button class="chip" data-flag="nostudent">不需要学生邮箱</button>
<button class="chip" data-flag="alive">只看正常的</button>
</div>
</div>
<div id="list"></div>
<footer>
发现失效或有新羊毛？<a href="__REPO__/issues/new/choose">在 GitHub 提交</a>，或直接改 <a href="__REPO__/blob/master/deals.json">deals.json</a> 发 PR。<br>
数据以官方页面为准；"疑似结束"是根据页面文字自动判断，可能误报。· 源码 <a href="__REPO__">wzkzs/deal-radar</a>
</footer>
</main>
<script id="data" type="application/json">__DATA__</script>
<script>
const deals=JSON.parse(document.getElementById('data').textContent);
const st={q:'',cat:'',flags:new Set()};
const esc=s=>String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const yn=(v,yes,no)=>v===true?yes:v===false?no:'';
function render(){
  const q=st.q.trim().toLowerCase();
  const out=deals.filter(d=>{
    if(st.cat&&d.category!==st.cat)return false;
    if(st.flags.has('nocard')&&d.card!==false)return false;
    if(st.flags.has('nostudent')&&d.student===true)return false;
    if(st.flags.has('alive')&&!(d.health==='ok'||d.health==='unchecked'))return false;
    if(q&&!(d.name+' '+d.what+' '+d.who+' '+d.claim+' '+d.notes+' '+d.category_label).toLowerCase().includes(q))return false;
    return true;
  });
  document.getElementById('list').innerHTML=out.length?out.map(d=>{
    const b=[yn(d.card,'需绑卡','不用绑卡'),yn(d.student,'需学生邮箱',''),yn(d.china,'大陆可用','大陆不可用')].filter(Boolean).map(x=>'<span>'+x+'</span>').join('');
    return '<article class="deal" id="'+esc(d.id)+'"><div><span class="tag">'+esc(d.category_label)+'</span><span class="tag" title="'+esc(d.health_label)+'">'+d.health_icon+' '+esc(d.health_label)+'</span></div>'+
    '<h2>'+esc(d.name)+'</h2><div class="what">'+esc(d.what)+'</div>'+
    (d.who?'<div class="meta">适用：'+esc(d.who)+'</div>':'')+
    '<div class="badges">'+b+'</div>'+
    '<details><summary>怎么领</summary><p>'+esc(d.claim)+'</p>'+(d.notes?'<p class="meta">备注：'+esc(d.notes)+'</p>':'')+
    (d.verified?'<p class="meta">人工核实：'+esc(d.verified)+'</p>':'')+'</details>'+
    (d.evidence?'<div class="ev">自动检查看到：'+esc(d.evidence)+'</div>':'')+
    (d.url?'<p class="meta"><a href="'+esc(d.url)+'" target="_blank" rel="noopener">官方页面 →</a></p>':'')+'</article>';
  }).join(''):'<div class="empty">没有符合条件的羊毛</div>';
}
document.getElementById('q').addEventListener('input',e=>{st.q=e.target.value;render();});
document.getElementById('chips').addEventListener('click',e=>{
  const c=e.target.closest('.chip');if(!c)return;
  if(c.dataset.flag!==undefined){const f=c.dataset.flag;st.flags.has(f)?st.flags.delete(f):st.flags.add(f);c.classList.toggle('on');}
  else{st.cat=c.dataset.cat;document.querySelectorAll('[data-cat]').forEach(x=>x.classList.toggle('on',x===c));}
  render();
});
render();
</script>
</body>
</html>
"""


def build(data, report):
    items = rows(data, report)
    counts = {}
    for item in items:
        counts[item["health"]] = counts.get(item["health"], 0) + 1
    cats = []
    for item in items:
        if item["category"] not in cats:
            cats.append(item["category"])
    chips = "\n".join(
        f'<button class="chip" data-cat="{html.escape(c)}">{html.escape(CATEGORY_LABELS.get(c, c))}</button>'
        for c in cats
    )
    # </script> inside the JSON would end the data block early.
    payload = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
    checked = beijing_time((report or {}).get("run_at")) or "还没有运行过"
    replacements = {
        "__COUNT__": str(len(items)),
        "__CHECKED__": checked,
        "__OK__": str(counts.get("ok", 0)),
        "__WARN__": str(counts.get("warning", 0)),
        "__BAD__": str(sum(counts.get(k, 0) for k in ("blocked_bot", "broken", "unreachable"))),
        "__CAT_CHIPS__": chips,
        "__REPO__": REPO_URL,
        "__DATA__": payload,
    }
    page = PAGE
    for key, value in replacements.items():
        page = page.replace(key, value)
    return page


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default="site")
    args = ap.parse_args()
    data, report = load(args.root)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "index.html"), "w", encoding="utf-8") as f:
        f.write(build(data, report))
    if report:
        with open(os.path.join(args.out, "latest.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False)
    print(f"wrote {args.out}/index.html ({len(data['deals'])} deals)")


if __name__ == "__main__":
    main()
