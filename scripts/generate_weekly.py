#!/usr/bin/env python3
"""My Leisure Time 完整周报：数据统计 + ARK话题分析 + HTML + 飞书"""
import json, os, datetime, urllib.request, collections, sys

TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "")
FEISHU = os.environ.get("FEISHU_MLT_WEBHOOK", "")
ARK_KEY = os.environ.get("ARK_API_KEY", "")
SUPABASE_URL = "https://rryzofimrehmkijkckrm.supabase.co"
SUPABASE_KEY = "sb_publishable_oyewqnQ8AnitAOD94Qg0nA_v6Zqkr7r"
CACHE_FILE = "weekly_cache.json"

CHANNELS = {
    "chat-area": "1427632605616144428",
    "weekly-challenge": "1498216250520895508",
    "newbie-help-corner": "1427632515417509939",
    "creation-gallery": "1427632735215812678",
    "fan-creations": "1454017168445542450",
    "room-decor": "1454015258644713492",
    "outfit-styling": "1454015462307532852",
    "strategy-chat": "1427632675962884216",
    "show-us-your-pet": "1474216653347754004",
    "inspiration-station": "1462724384778227920",
}

def dd(channel_id, before=None):
    data = json.dumps({"action":"list_messages","data":{"channel_id":channel_id,"limit":100,"before":before} if before else {"channel_id":channel_id,"limit":100},"token":TOKEN}).encode()
    req = urllib.request.Request(f"{SUPABASE_URL}/functions/v1/discord-proxy",data=data,headers={"Content-Type":"application/json","Authorization":f"Bearer {SUPABASE_KEY}"})
    return json.loads(urllib.request.urlopen(req,timeout=15).read())

def cw_full(channel_id):
    """Full count with speaker IDs, daily breakdown, samples, and user ranking."""
    count,speakers,daily,user_counts,samples=0,set(),collections.Counter(),collections.Counter(),[]
    cutoff=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=7)
    before=None
    for _ in range(60):
        try:msgs=dd(channel_id,before)
        except:break
        if not msgs or not isinstance(msgs,list):break
        for m in msgs:
            ts=m.get("timestamp","")
            if not ts:continue
            dt=datetime.datetime.fromisoformat(ts.replace("Z","+00:00"))
            if dt>=cutoff:
                author=m.get("author",{})
                if not author.get("bot"):
                    count+=1
                    uid=author.get("id","")
                    uname=author.get("username","?")
                    speakers.add(uid)
                    daily[dt.strftime("%m-%d")]+=1
                    user_counts[uname]+=1
                    if len(samples)<40:
                        c=m.get("content","")[:200].strip()
                        if c: samples.append(c)
            else:return count,speakers,daily,user_counts,samples
        before=msgs[-1]["id"]
    return count,speakers,daily,user_counts,samples

def quick_count(channel_id):
    cutoff=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=7)
    count,before=0,None
    for _ in range(30):
        try:msgs=dd(channel_id,before)
        except:break
        if not msgs or not isinstance(msgs,list):break
        for m in msgs:
            ts=m.get("timestamp","")
            if not ts:continue
            dt=datetime.datetime.fromisoformat(ts.replace("Z","+00:00"))
            if dt>=cutoff:
                if not m.get("author",{}).get("bot"):count+=1
            else:return count
        before=msgs[-1]["id"]
    return count

def arkanalyze(messages):
    meaningful = [m for m in messages if len(m.strip()) > 3]
    if not meaningful: return {"hot_discussions":[],"user_sentiment":"","pain_points":[],"highlights":[],"notable_quotes":[],"emerging_topics":"","keyword_cloud":[],"weekly_summary":""}
    text="\n".join(f"{i+1}. {m}" for i,m in enumerate(meaningful[:80]))
    prompt=f"""你是资深游戏社群运营分析师。仔细阅读以下本周 Discord 聊天记录，做深入分析。

返回纯JSON（不要markdown代码块，不要省略任何字段）：
{{"hot_discussions":[{{"theme":"15字主题","detail":"100字以上：具体聊什么、不同观点、谁主导、结论","buzz":"🔥高/📊中/💬一般","participants":"大概人数"}}],"user_sentiment":"50字：正/负面占比%、情绪趋势","pain_points":["50字以上：具体抱怨什么、影响多大"],"highlights":["30字以上：具体事件、反响"],"notable_quotes":["至少6条英文原文"],"emerging_topics":"30字：新趋势","keyword_cloud":["10个高频词"],"weekly_summary":"80字：本周总结+运营建议"}}

要求：
1. 每条都要具体有信息量，不泛泛而谈
2. pain_points 写出抱怨的具体游戏机制/功能
3. quotes 保留英文原文，至少6条
4. 运营视角：这个信息意味着什么
5. 中文分析，quotes保留英文

聊天记录：
{text}"""
    data=json.dumps({"model":"deepseek-v4-flash-260425","input":[{"role":"user","content":[{"type":"input_text","text":prompt}]}]}).encode()
    req=urllib.request.Request("https://ark.cn-beijing.volces.com/api/v3/responses",data=data,
        headers={"Content-Type":"application/json","Authorization":f"Bearer {ARK_KEY}"})
    resp=json.loads(urllib.request.urlopen(req,timeout=90).read())
    for item in resp.get("output",[]):
        if item.get("type")=="message":
            for c in item.get("content",[]):
                if c.get("type")=="output_text":
                    try:
                        raw=c.get("text","").strip()
                        for fence in ["```json","```"]: raw=raw.replace(fence,"")
                        return json.loads(raw)
                    except: return {"hot_discussions":[],"user_sentiment":c.get("text","")[:200],"pain_points":[],"highlights":[],"notable_quotes":[],"emerging_topics":"","keyword_cloud":[],"weekly_summary":""}
    return {"hot_discussions":[],"user_sentiment":"分析失败","pain_points":[],"highlights":[],"notable_quotes":[],"emerging_topics":"","keyword_cloud":[],"weekly_summary":""}


def fmt_change(c,p):
    if p==0 and c==0:return "0%"
    if p==0:return "新增"
    pct=(c-p)/p*100
    return f"{'+'if pct>=0 else''}{pct:.0f}%"

def load_cache():
    try:
        with open(CACHE_FILE) as f: return json.load(f)
    except: return {"weeks":[]}

def save_cache(data):
    with open(CACHE_FILE,"w") as f:json.dump(data,f,ensure_ascii=False)

# ══════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════
now=datetime.datetime.now(datetime.timezone.utc)
week_start=now-datetime.timedelta(days=7)
week_label=f"{week_start.strftime('%m/%d')}-{now.strftime('%m/%d')}"
week_key=now.strftime("W%U")
month_cn=f"{now.year}年{now.month}月"
print(f"📊 My Leisure Time 周报 · {week_label}")
print("━"*60)

# Step 1: Collect main channel full data
print("📡 采集 chat-area 全量数据...")
mc,main_speakers,daily,user_rank,samples=cw_full(CHANNELS["chat-area"])
mc_speakers=len(main_speakers)
top_users=user_rank.most_common(10)
print(f"  ✅ chat-area: {mc}条 ({mc_speakers}人) | 样本{len(samples)}条")

# Step 2: Quick count other channels + collect samples
chan_data={}
all_samples=list(samples[:30])  # start with main channel samples
for name,cid in CHANNELS.items():
    if name=="chat-area":
        chan_data[name]=mc
        continue
    sys.stdout.write(f"  📡 #{name}: ");sys.stdout.flush()
    c=quick_count(cid)
    chan_data[name]=c
    print(f"{c}条")
    # Grab a few samples from active channels
    if c>20:
        try:
            msgs=dd(cid)[:10]
            for m in msgs:
                ct=m.get("content","")[:200].strip()
                if ct and not m.get("author",{}).get("bot"):
                    all_samples.append(ct)
        except:pass

total=sum(chan_data.values())
active_chan=sum(1 for c in chan_data.values() if c>0)
daily_avg=total//7

print(f"\n📊 总计: {total}条 | 日均{daily_avg}条 | {active_chan}/10频道活跃")

# Step 3: Load cache for comparison
cache=load_cache()
prev_week=cache["weeks"][-1] if cache["weeks"] else None
prev_total=prev_week.get("total",0) if prev_week else 0
prev_speakers=prev_week.get("speakers_chat",set()) if prev_week else set()
if isinstance(prev_speakers,list): prev_speakers=set(prev_speakers)
new_speakers=main_speakers-prev_speakers
returning_speakers=main_speakers&prev_speakers

# Step 4: ARK Analysis
print("\n🤖 ARK 话题分析...")
print(f"  📝 样本数: {len(all_samples)} 条消息")
if all_samples:
    print(f"  📝 样本总字符: {sum(len(m) for m in all_samples)}")
    print(f"  📝 第一条: {all_samples[0][:100]}")
analysis=arkanalyze(all_samples)
print(f"  🏷️ keyword_cloud: {analysis.get('keyword_cloud',[])}")
print(f"  📝 weekly_summary: {analysis.get('weekly_summary','')[:80]}")
topics_list = [d.get('theme','') for d in analysis.get('hot_discussions',[])]
print(f"  🔥 话题: {', '.join(topics_list[:5])}")
print(f"  💬 情绪: {analysis.get('user_sentiment','?')[:80]}")
print(f"  ⚠️ 痛点: {', '.join(analysis.get('pain_points',[])[:3])}")

# Step 5: Generate HTML
print("\n🌐 生成 HTML...")

# Daily chart
daily_items=sorted(daily.items())
max_d= max(daily.values()) if daily else 1
daily_bars=""
for day,val in daily_items[-7:]:
    h=max(int(val/max_d*120),4)
    daily_bars+=f'<div class="daily-bar"><div class="bar" style="height:{h}px"></div><div class="val-label">{val}</div><div class="day-label">{day}</div></div>'

# Channel table
chan_rows=""
for name in sorted(chan_data.keys(),key=lambda x:-chan_data[x]):
    c=chan_data[name]; icon="🔥" if c>200 else "📊" if c>50 else "💤" if c>0 else "⛔"
    chan_rows+=f'<tr class="{"dim" if c==0 else ""}"><td>{icon} #{name}</td><td class="num">{c:,}</td></tr>'

# TOP 10
medals=["🥇","🥈","🥉"];medal_c=["#00d4ff","#b388ff","#ffab00"]
top_html=""
for i,(name,score) in enumerate(top_users):
    if i<3:top_html+=f'<li><span class="rank" style="color:{medal_c[i]}">{medals[i]}</span><span class="name">{name}</span><span class="score">~{score}条</span></li>'
    else:top_html+=f'<li><span class="rank">#{i+1}</span><span class="name">{name}</span><span class="score">~{score}条</span></li>'

# Generate rich discussion cards
discussion_cards=""
buzz_bg={"🔥高":"rgba(255,107,107,.1)","📊中":"rgba(255,171,0,.1)","💬一般":"rgba(100,100,255,.1)"}
buzz_border={"🔥高":"rgba(255,107,107,.25)","📊中":"rgba(255,171,0,.25)","💬一般":"rgba(100,100,255,.15)"}
for d in analysis.get("hot_discussions",[]):
    bg=buzz_bg.get(d.get("buzz",""),"rgba(255,255,255,.05)")
    bd=buzz_border.get(d.get("buzz",""),"rgba(255,255,255,.1)")
    discussion_cards+=f'''<div class="disc-card" style="border-color:{bd};background:{bg}">
<div class="disc-header"><span class="buzz-badge">{d.get("buzz","")}</span> {d.get("theme","")}</div>
<div class="disc-body">{d.get("detail","")}</div>
</div>'''

# Pain points
pain_html=""
for p in analysis.get("pain_points",[]):
    pain_html+=f'<li class="pain-item">⚠️ {p}</li>'

# Highlights
high_html=""
for h in analysis.get("highlights",[]):
    high_html+=f'<li class="highlight-item">✨ {h}</li>'

# Quotes
quotes_html=""
for q in analysis.get("notable_quotes",[]):
    quotes_html+=f'<div class="quote-card">「{q}」</div>'

# Activity drop alert
alert_html=""
if prev_total>0:
    drop_pct=(total-prev_total)/prev_total*100
    if drop_pct<-30:
        alert_html=f'<div class="alert">🚨 活跃度突降预警：本周消息量较上周下跌 {abs(int(drop_pct))}%，请关注社群活跃度变化</div>'
    elif drop_pct>50:
        alert_html=f'<div class="alert" style="border-color:rgba(0,230,118,.3)">📈 活跃度大幅上升：本周消息量较上周增长 {int(drop_pct)}%</div>'

# Sentiment display
user_sent=analysis.get("user_sentiment","")
sent_color="#8892b0"

keyword_html = ""
if analysis.get("keyword_cloud"):
    print(f"  DEBUG: keyword_cloud is TRUTHY: {len(analysis.get('keyword_cloud',[]))} items")
    tags = " ".join(f'<span class="tag kw" style="background:rgba(0,212,255,.1);border-color:rgba(0,212,255,.2);color:#00d4ff">{w}</span>' for w in analysis["keyword_cloud"])
    keyword_html = f'<div class="section"><div class="section-title"><span class="icon">🏷️</span> 高频关键词</div><div class="tags-area">{tags}</div></div>'
else:
    print(f"  DEBUG: keyword_cloud is FALSY: {repr(analysis.get('keyword_cloud'))}")

summary_html = ""
if analysis.get("weekly_summary"):
    print(f"  DEBUG: weekly_summary is TRUTHY: {len(analysis.get('weekly_summary',''))} chars")
    summary_html = f'<div class="section"><div class="section-title"><span class="icon">📝</span> 本周运营总结</div><p style="color:#e0e6f0;font-size:14px;line-height:1.8">{analysis["weekly_summary"]}</p></div>'
else:
    print(f"  DEBUG: weekly_summary is FALSY: {repr(analysis.get('weekly_summary'))}")

html=f'''<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>My Leisure Time · 周报 {week_label}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{background:#0a0e17;color:#e0e6f0;font-family:-apple-system,'Inter','Segoe UI',sans-serif;min-height:100vh}}
.container{{max-width:1100px;margin:0 auto;padding:20px}}
.header{{text-align:center;padding:40px 0 30px;border-bottom:1px solid rgba(0,255,255,.08);margin-bottom:28px}}
.header .logo{{font-size:13px;color:#00d4ff;letter-spacing:3px;text-transform:uppercase;margin-bottom:8px}}
.header h1{{font-size:34px;font-weight:700;background:linear-gradient(135deg,#00d4ff,#7b2ff7);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text}}
.header .subtitle{{color:#8892b0;font-size:14px;margin-top:6px}}
.header .badge{{display:inline-block;background:rgba(0,212,255,.1);border:1px solid rgba(0,212,255,.3);color:#00d4ff;padding:4px 14px;border-radius:12px;font-size:11px;margin-top:10px}}
/* KPI */
.kpi-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-bottom:26px}}
.kpi-card{{background:linear-gradient(135deg,rgba(20,30,60,.8),rgba(15,20,40,.8));border:1px solid rgba(0,212,255,.1);border-radius:14px;padding:18px 20px;position:relative;overflow:hidden}}
.kpi-card::before{{content:'';position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,#00d4ff,#7b2ff7);opacity:.5}}
.kpi-card .label{{color:#8892b0;font-size:11px;font-weight:500;text-transform:uppercase;letter-spacing:1px}}
.kpi-card .value{{font-size:30px;font-weight:700;margin:6px 0 3px;letter-spacing:-1px}}
.kpi-card .muted{{font-size:12px;color:#5a6480;margin-top:2px}}
.kpi-card .change{{font-size:12px;font-weight:500;margin-top:2px}}
.kpi-card .change.up{{color:#00e676}}.kpi-card .change.down{{color:#ff6b6b}}
.blue{{color:#00d4ff}}.green{{color:#00e676}}.pink{{color:#ff6b9d}}.orange{{color:#ffab00}}.purple{{color:#b388ff}}
/* Sections */
.section{{background:linear-gradient(135deg,rgba(20,30,60,.5),rgba(15,20,40,.5));border:1px solid rgba(0,212,255,.06);border-radius:14px;padding:24px;margin-bottom:20px}}
.section-title{{font-size:16px;font-weight:600;color:#00d4ff;margin-bottom:16px;display:flex;align-items:center;gap:8px}}
.section-title .icon{{font-size:18px}}
.two-col{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}
@media(max-width:768px){{.two-col{{grid-template-columns:1fr}}.kpi-grid{{grid-template-columns:repeat(2,1fr)}}}}
/* Tables */
.data-table{{width:100%;border-collapse:collapse;font-size:12.5px}}
.data-table th{{color:#5a6480;font-weight:500;text-transform:uppercase;letter-spacing:.5px;padding:9px;text-align:left;border-bottom:1px solid rgba(255,255,255,.05);font-size:10px}}
.data-table td{{padding:9px;border-bottom:1px solid rgba(255,255,255,.03)}}
.data-table tr:hover td{{background:rgba(0,212,255,.02)}}
.data-table .num{{text-align:right;font-weight:500}}
.data-table .dim td{{opacity:.35}}
/* Chart */
.daily-chart{{display:flex;gap:6px;align-items:flex-end;height:140px;padding:12px 0;justify-content:center}}
.daily-bar{{flex:1;max-width:80px;display:flex;flex-direction:column;align-items:center;gap:3px}}
.daily-bar .bar{{width:100%;border-radius:4px 4px 0 0;min-height:4px;background:linear-gradient(180deg,#00d4ff,rgba(0,212,255,.15))}}
.daily-bar .val-label{{font-size:9px;font-weight:600;color:#e0e6f0}}
.daily-bar .day-label{{font-size:9px;color:#5a6480;margin-top:1px}}
/* Tags */
.tag{{display:inline-block;border:1px solid;border-radius:20px;padding:3px 12px;font-size:11px;margin:3px 4px;font-weight:500}}
.tag.kw{{border-radius:6px;font-size:10px;padding:2px 8px}}
.tags-area{{line-height:2}}
/* Rank */
.rank-list{{list-style:none}}
.rank-list li{{display:flex;align-items:center;padding:7px 10px;margin:2px 0;background:rgba(0,0,0,.15);border-radius:8px;gap:10px;font-size:12px}}
.rank-list .rank{{font-weight:700;font-size:14px;min-width:28px;text-align:center}}
.rank-list .name{{flex:1}}
.rank-list .score{{font-weight:600;color:#00d4ff}}
/* Alert */
.alert{{background:rgba(255,107,107,.08);border:1px solid rgba(255,107,107,.25);border-radius:10px;padding:12px 18px;margin-bottom:16px;font-size:13px;color:#ff6b6b}}
/* Footer */
/* Discussion cards */
.disc-card{{border:1px solid;border-radius:10px;padding:14px 18px;margin-bottom:10px}}
.disc-header{{font-weight:600;font-size:14px;margin-bottom:6px;color:#e0e6f0}}
.disc-body{{font-size:12.5px;color:#8892b0;line-height:1.6}}
.buzz-badge{{font-size:10px;margin-right:6px}}
/* Pain/Highlight lists */
.pain-list,.highlight-list{{list-style:none}}
.pain-item,.highlight-item{{padding:6px 10px;margin:4px 0;background:rgba(0,0,0,.15);border-radius:6px;font-size:12.5px;color:#e0e6f0}}
.pain-item{{border-left:3px solid rgba(255,107,107,.5)}}
.highlight-item{{border-left:3px solid rgba(0,230,118,.5)}}
/* Quotes */
.quotes-area{{display:flex;flex-wrap:wrap;gap:8px}}
.quote-card{{background:rgba(0,212,255,.05);border:1px solid rgba(0,212,255,.12);border-radius:8px;padding:10px 14px;font-size:12px;color:#c0c8d8;font-style:italic;flex:1;min-width:200px}}
.footer{{text-align:center;padding:24px;color:#5a6480;font-size:11px}}
.footer p{{margin-top:3px}}
</style></head>
<body><div class="container">

<div class="header">
  <div class="logo">📊 Weekly Community Report</div>
  <h1>My Leisure Time</h1>
  <div class="subtitle">{week_label} · 社群周报 · {now.strftime('%Y/%m/%d')} 生成</div>
  <span class="badge">🤖 Mochi Bot · 话题分析 by DeepSeek</span>
</div>

{alert_html}

<!-- ═══ 核心指标 KPI ═══ -->
<div class="kpi-grid">
  <div class="kpi-card"><div class="label">🗣️ 全频道消息</div><div class="value blue">{total:,}</div><div class="muted">日均 {daily_avg:,} 条</div>
    <div class="change {'up' if total>=prev_total else 'down'}">环比 {fmt_change(total,prev_total)}</div>
  </div>
  <div class="kpi-card"><div class="label">💬 chat-area</div><div class="value green">{mc:,}</div><div class="muted">👥 {mc_speakers} 人发言</div></div>
  <div class="kpi-card"><div class="label">🆕 新发言者</div><div class="value pink">{len(new_speakers):,}</div><div class="muted">本周首次说话</div></div>
  <div class="kpi-card"><div class="label">🔄 回流用户</div><div class="value orange">{len(returning_speakers):,}</div><div class="muted">上周也发言了</div></div>
  <div class="kpi-card"><div class="label">📡 活跃频道</div><div class="value purple">{active_chan}<span style="font-size:14px;color:#8892b0"> /{len(CHANNELS)}</span></div><div class="muted">本周有消息的频道</div></div>
  <div class="kpi-card"><div class="label">😊 社群氛围</div><div class="value" style="color:#00d4ff;font-size:22px">详细分析</div><span style="font-size:11px;color:#8892b0">见下方讨论区</span></div>
</div>

<!-- ═══ 话题 & 情绪 ═══ -->
<div class="section">
  <div class="section-title"><span class="icon">🔥</span> 热议话题详情 · LLM 分析</div>
  {discussion_cards or '<p style="color:#5a6480">暂无分析数据</p>'}
</div>

<div class="two-col">
<div class="section">
  <div class="section-title"><span class="icon">⚠️</span> 关注痛点</div>
  <ul class="pain-list">{pain_html or '<li style="color:#5a6480">本周无特别痛点</li>'}</ul>
</div>
<div class="section">
  <div class="section-title"><span class="icon">✨</span> 本周亮点</div>
  <ul class="highlight-list">{high_html or '<li style="color:#5a6480">暂无亮点</li>'}</ul>
</div>
</div>

<div class="section">
  <div class="section-title"><span class="icon">💬</span> 代表发言摘录</div>
  <div class="quotes-area">{quotes_html or '<p style="color:#5a6480">暂无代表发言</p>'}</div>
{f'<div style="margin-top:12px;padding:10px;background:rgba(0,212,255,.05);border-radius:8px;font-size:12px;color:#8892b0">🔮 新趋势：{analysis.get("emerging_topics","")}</div>' if analysis.get("emerging_topics") else ''}

{keyword_html}

{summary_html}
</div>

<!-- ═══ 日活跃趋势 ═══ -->
<div class="section">
  <div class="section-title"><span class="icon">📈</span> chat-area 日活跃趋势（近 7 天）</div>
  <div class="daily-chart">{daily_bars}</div>
  <p style="text-align:center;color:#5a6480;font-size:10px;margin-top:6px">💡 非 Bot 消息量 · 条/天</p>
</div>

<!-- ═══ 频道分布 + TOP10 ═══ -->
<div class="two-col">
<div class="section">
  <div class="section-title"><span class="icon">📡</span> 各频道消息分布</div>
  <table class="data-table">
    <tr><th>频道</th><th class="num">消息量</th></tr>
    {chan_rows}
  </table>
  <div style="margin-top:8px;font-size:10px;color:#5a6480">🔥>200 📊>50 💤≤50 ⛔无消息</div>
</div>

<div class="section">
  <div class="section-title"><span class="icon">🏆</span> TOP 10 活跃成员</div>
  <ul class="rank-list">{top_html}</ul>
</div>
</div>

<!-- ═══ 分类指标 ═══ -->
<div class="section">
  <div class="section-title"><span class="icon">📋</span> 分类数据指标</div>
  <table class="data-table">
    <tr><th>类别</th><th class="num">本周</th><th>说明</th></tr>
    <tr><td>🎨 作品分享</td><td class="num">{chan_data.get('fan-creations',0)+chan_data.get('creation-gallery',0):,}</td><td>creation-gallery + fan-creations</td></tr>
    <tr><td>🌱 新人求助</td><td class="num">{chan_data.get('newbie-help-corner',0):,}</td><td>newbie-help-corner</td></tr>
    <tr><td>🎯 攻略讨论</td><td class="num">{chan_data.get('strategy-chat',0):,}</td><td>strategy-chat</td></tr>
    <tr><td>🥂 周挑战</td><td class="num">{chan_data.get('weekly-challenge',0):,}</td><td>weekly-challenge</td></tr>
    <tr><td>🐈 宠物分享</td><td class="num">{chan_data.get('show-us-your-pet',0):,}</td><td>show-us-your-pet</td></tr>
    <tr><td>🌟 灵感参考</td><td class="num">{chan_data.get('inspiration-station',0):,}</td><td>inspiration-station</td></tr>
    <tr><td>🧹 房间装饰</td><td class="num">{chan_data.get('room-decor',0):,}</td><td>room-decor</td></tr>
    <tr><td>👕 穿搭展示</td><td class="num">{chan_data.get('outfit-styling',0):,}</td><td>outfit-styling</td></tr>
  </table>
</div>

<div class="footer">
  <p>🤖 由 GitHub Actions 自动生成 · {now.strftime('%Y年%m月%d日 %H:%M')} UTC</p>
  <p>数据来源: Discord · My Leisure Time · 话题分析: DeepSeek V4 Flash · 通过 ARK API</p>
</div>

</div></body></html>'''

with open("index.html","w") as f:
    f.write(html)
print("✅ HTML 已生成")

# Step 6: Save cache
this_week={
    "week":week_key,"label":week_label,"total":total,"chat_area":mc,
    "speakers_chat":list(main_speakers),"speakers_count":mc_speakers,
    "chan_data":chan_data,"top_users":[(u,c) for u,c in top_users],
    "user_sentiment":analysis.get("user_sentiment",""),
    "hot_discussions":analysis.get("hot_discussions",[]),
    "pain_points":analysis.get("pain_points",[]),
    "date":now.isoformat()
}
cache["weeks"].append(this_week)
if len(cache["weeks"])>8:cache["weeks"]=cache["weeks"][-8:]
save_cache(cache)
print("💾 缓存已保存")

# Step 7: Feishu
print("\n📤 推送飞书...")
top5=""; i=0
for name in sorted(chan_data.keys(),key=lambda x:-chan_data[x])[:5]:
    c=chan_data[name]; i+=1
    top5+=f"\n{i}. #{name}: {c:,}条"
ns=len(new_speakers); rs=len(returning_speakers)

topics_for_feishu = [d.get('theme','') for d in analysis.get('hot_discussions',[])]
pain_pts = analysis.get('pain_points',[])

text=f"""📢 chat-area：**{mc:,}** 条（👥 {mc_speakers}人）
🗣️ 全频道总计：**{total:,}** 条 · 日均 **{daily_avg:,}** 条
🆕 新发言：{ns}人 · 🔄 回流：{rs}人

🔥 **LLM 话题分析**：
{', '.join(topics_for_feishu[:5])}
{analysis.get("user_sentiment","")}

📡 **频道 TOP 5**：{top5}"""

if pain_pts:
    text+=f"\n\n⚠️ 痛点：{'；'.join(pain_pts[:3])}"
if analysis.get('weekly_summary'):
    text+=f"\n\n📝 {analysis.get('weekly_summary','')[:200]}"

payload=json.dumps({
    "msg_type":"interactive",
    "card":{
        "header":{"title":{"content":f"📊 My Leisure Time 周报 · {week_label}","tag":"plain_text"},"template":"blue"},
        "elements":[
            {"tag":"div","text":{"content":text,"tag":"lark_md"}},
            {"tag":"action","actions":[{"tag":"button","text":{"content":"🌐 查看完整周报","tag":"plain_text"},"url":"https://jiashi65.github.io/yoyo-mlt-report/","type":"primary"}]},
            {"tag":"note","elements":[{"tag":"plain_text","content":"🤖 Mochi Bot · LLM分析 by ARK DeepSeek · 每周一更新"}]}
        ]
    }
}).encode()
try:
    urllib.request.urlopen(urllib.request.Request(FEISHU,data=payload,headers={"Content-Type":"application/json"}))
    print("✅ 已推送到飞书！")
except Exception as e:
    print(f"⚠️ 推送失败: {e}")

print(f"\n✅ 周报完成！总计 {total:,} 条消息 · {len(main_speakers)} 人参与 · {active_chan} 个频道活跃")
