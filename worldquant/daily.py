#!/usr/bin/env python3
"""
One command a day:  python3 daily.py

  1. Simulates in batches (about 1,500 a day by default; BRAIN allows 5,000):
       usa 300 (Power Pool, AQP) | asi 200 (themes) | chn 250 (CAC) | eur 150 |
       new 400 (JPN, IND, KOR, TWN, HKG - 80 each) | glb 100 | amr 100
     Control+C once skips to the next batch.
  2. Picks today's best 4 alphas (the Daily Limit that counts for pay), at most 2 pure Power Pool
     (BRAIN's Power Pool quota), one per pyramid first.
  3. Reads your submitted alphas from BRAIN and writes results/dashboard.html, then opens it:
     today's target, weekly simulations, 100-alpha progress, submission days, pyramids,
     Genius progress, what failed and how to fix it, and the base-fee factors from the
     India Base Fee Calculation page (we can't compute exact dollars - WorldQuant doesn't
     publish the functions - so it tracks the inputs and the payments you record).

Nothing is submitted automatically: open each pick, click Check Submission, then submit.

    python3 daily.py                 # simulate + dashboard
    python3 daily.py --only chn,asi=300   # only some batches (optionally with their own budgets)
    python3 daily.py --scale 2       # double every batch
    python3 daily.py --dashboard     # only rebuild the dashboard (no simulations)

Record payments (shown on the dashboard) in results/earnings.json, e.g.
    {"payments": [{"date": "2026-12-05", "usd": 1.30, "note": "first consultant alpha"}]}
"""
import argparse
import csv
import html
import json
import os
import re
import webbrowser
from collections import Counter
from datetime import date, datetime, timedelta

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")      # BRAIN's day runs on US Eastern time
except Exception:                          # pragma: no cover
    ET = None

import brain_ideas as bi
from brain_search import API, PLATFORM, Brain, credentials
from ideas import IDEAS

DASHBOARD = f"{bi.RESULTS}/dashboard.html"
PICKS_FILE = f"{bi.RESULTS}/picks.json"
esc = html.escape
EARNINGS = f"{bi.RESULTS}/earnings.json"
CONSULTANT_SINCE = "2026-11-27"            # first consultant base payment; Genius counts from here
DAILY_LIMIT, WEEKLY_SIMS, TARGET_ALPHAS = 4, 2500, 100
EXPERT_SIGNALS, EXPERT_PYRAMIDS = 20, 10

FIX_TIPS = {
    "LOW_SUB_UNIVERSE_SHARPE": "Profit sits in small stocks: try a liquid universe (TOP1000/TOP500), sector grouping, or a slower signal.",
    "LOW_ROBUST_UNIVERSE_SHARPE.WITH_RATIO": "Fails the robust universe (ASI/CHN): favour broad, liquid signals; avoid size tilts.",
    "LOW_ROBUST_UNIVERSE_RETURNS": "Robust-universe returns too low: same fix as above - liquid, broad signals.",
    "LOW_ASI_JPN_SHARPE": "Weak in Japan: ASI alphas need Japan Sharpe >= 1 - use signals that work in large, liquid names.",
    "CONCENTRATED_WEIGHT": "Too few stocks hold the weight: sparse field - longer ts_backfill, rank/group_rank, wider universe.",
    "HIGH_TURNOVER": "Trades too much: raise decay, smooth with ts_mean, longer windows.",
    "LOW_TURNOVER": "Barely trades (<1%): the field rarely changes - use its change (ts_delta) or a shorter window.",
    "LOW_2Y_SHARPE": "Recent 2 years weak: the signal may be fading - check the yearly table; prefer ideas that still work.",
    "LOW_SHARPE": "Below the Sharpe cutoff: refine the idea (better field/peer group), not the parameters.",
    "LOW_FITNESS": "Fitness low: returns small for the turnover - reduce turnover or strengthen the signal.",
    "LOW_RETURNS": "Returns too low (CHN needs 8%): stronger signal or less neutralization.",
    "POWER_POOL_CORRELATION": "Too close to one of your Power Pool alphas: needs a genuinely different idea.",
    "SELF_CORRELATION": "Too close to your own submitted alphas: different dataset or idea.",
    "PROD_CORRELATION": "Crowded idea: use unused fields / less-used datasets.",
}


def et_today():
    return datetime.now(ET).date() if ET else date.today()


def to_et(ts):
    try:
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return d.astimezone(ET).date() if ET else d.date()
    except Exception:
        return None


# Batches: (title, which ideas, default simulations). Run all, or pick with --only chn,asi=300
NEW_REGIONS = ("JPN", "IND", "GBR", "DEU", "KOR", "TWN", "HKG")
BATCHES = {
    "usa": ("USA - Power Pool, AQP, pyramids", lambda i: i["region"] == "USA", 300),
    "asi": ("ASI - themes (Crowding/RAM), Power Pool", lambda i: i["region"] == "ASI", 200),
    "chn": ("China competition (CAC 2026, ends Jan 3)", lambda i: i["region"] == "CHN", 250),
    "eur": ("EUR - Power Pool, pyramids", lambda i: i["region"] == "EUR", 150),
    "glb": ("GLB - global", lambda i: i["region"] == "GLB", 100),
    "m110": ("model110 everywhere (the ASI 2.8 signal in every region)", lambda i: i["name"].startswith("m110_"), 250),
    "new": ("New regions - JPN, IND, GBR, DEU, KOR, TWN, HKG (uncrowded pyramids)", lambda i: i["region"] in NEW_REGIONS, 400),
    "amr": ("AMR - Americas D0/D1 (x1.9 pyramid)", lambda i: i["region"] == "AMR", 100),
}
for _r in NEW_REGIONS:              # each new region on its own too: --only jpn
    BATCHES[_r.lower()] = (f"{_r} only", lambda i, r=_r: i["region"] == r, 100)
DEFAULT_ORDER = ["m110", "usa", "asi", "chn", "eur", "new", "glb", "amr"]


def parse_only(text, scale):
    """'chn,asi=300' -> [('chn', 250), ('asi', 300)]; empty -> every default batch."""
    out = []
    for part in (text.split(",") if text else DEFAULT_ORDER):
        name, _, n = part.strip().lower().partition("=")
        if name not in BATCHES:
            raise SystemExit(f"Unknown batch '{name}'. Choose from: {', '.join(BATCHES)}")
        out.append((name, int(n) if n else int(BATCHES[name][2] * scale)))
    return out


def simulate(brain, plan):
    finalists = []
    for name, budget in plan:
        title, test, _ = BATCHES[name]
        ideas = [i for i in IDEAS if test(i)]
        if not ideas or budget <= 0:
            continue
        bi.log(f"\n######## {title}: up to {budget} simulations "
               "(Control+C once = skip to the next batch) ########")
        groups = ([[i for i in ideas if i["region"] == r] for r in NEW_REGIONS] if name == "new" else [ideas])
        groups = [g for g in groups if g]
        for g in groups:            # "new": each region gets its share, so the last one isn't starved
            e = bi.Engine(brain, g, budget // len(groups))
            try:
                e.run()
            except KeyboardInterrupt:
                bi.log("Skipped by Control+C.")
            finalists += e.finalists
    return finalists


def _info(f):
    return f[5] if len(f) > 5 else {}


# One pick per criterion each day (first 4 submitted count for base pay; the rest still build
# pyramids, competitions and Genius). Order = priority when fewer alphas are available.
CRITERIA = [
    ("Power Pool (leaderboard + easy quota)", lambda f: _info(f).get("kind") == "powerpool"),
    ("AQP: USA alpha (Alpha Quality Project counts USA alphas)", lambda f: _info(f).get("region") == "USA"),
    ("China competition (CHN)", lambda f: _info(f).get("region") == "CHN"),
    ("ASI theme x2 (Crowding / RAM neutralization)", lambda f: _info(f).get("region") == "ASI"
        and _info(f).get("neut") in ("CROWDING", "REVERSION_AND_MOMENTUM")),
    ("New region pyramid (JPN / IND / GBR / DEU / KOR / TWN / HKG / AMR / GLB)", lambda f: _info(f).get("region")
        in NEW_REGIONS + ("AMR", "GLB")),
    ("Regular alpha, low prod-corr (value factor)", lambda f: _info(f).get("kind") == "regular"),
    ("New pyramid (category not picked yet)", lambda f: True),
]
DAILY_TARGET = 6


def pick_today(finalists):
    best = {}
    for f in sorted(finalists, key=lambda f: -f[1]):
        best.setdefault(f[0], f)
    ranked = sorted(best.values(), key=lambda f: ((f[4] if f[4] is not None else 0.7) >= 0.7, -f[1]))
    picks, used_pyr = [], set()
    is_pp = lambda f: _info(f).get("kind") == "powerpool"
    pp_full = lambda: sum(is_pp(p) for _, p in picks) >= bi.PP_DAILY   # Power Pool quota: 2 a day
    for name, test in CRITERIA:
        for f in ranked:
            if f in [p for _, p in picks] or not test(f) or (is_pp(f) and pp_full()):
                continue
            if name.startswith("New pyramid") and f[3] in used_pyr:
                continue
            picks.append((name, f))
            used_pyr.add(f[3])
            break
    for f in ranked:                                   # fill up to the target, new pyramids first
        if len(picks) >= DAILY_TARGET:
            break
        if f not in [p for _, p in picks] and f[3] not in used_pyr and not (is_pp(f) and pp_full()):
            picks.append(("Extra (new pyramid)", f))
            used_pyr.add(f[3])
    return picks


def sims_by_day():
    out = Counter()
    if os.path.exists(bi.CSV_FILE):
        for r in csv.DictReader(open(bi.CSV_FILE)):
            if r.get("alpha_id"):
                out[r["time"][:10]] += 1
    return out


def submitted(brain):
    try:
        return brain.submitted_alphas()
    except Exception as e:
        bi.log(f"Could not read submitted alphas: {e}")
        return []


def describe(a, meta):
    m = meta.get(a.get("id"), {})
    st = a.get("settings") or {}
    reg, dl = st.get("region", "?"), st.get("delay", "?")
    pyr = m.get("pyramid")
    if not pyr:
        p = a.get("pyramids") or []
        pyr = (p[0].get("name") if p and isinstance(p[0], dict) else None) or f"{reg}-D{dl}-?"
    names = [c.get("name", "") for c in (a.get("classifications") or []) if isinstance(c, dict)]
    tags = a.get("tags") or []
    kind = ("Power Pool" if "PowerPoolSelected" in tags or any("Power Pool" in n for n in names) else "Regular")
    if any("Single Data" in n or "ATOM" in n for n in names):
        kind += " + ATOM"
    stats = a.get("is") or {}
    return dict(id=a.get("id"), day=to_et(a.get("dateSubmitted") or ""), region=reg, delay=dl, pyramid=pyr,
                kind=kind, sharpe=stats.get("sharpe"), fitness=stats.get("fitness"),
                turnover=round(100 * stats["turnover"], 1) if stats.get("turnover") is not None else None,
                prod=m.get("prod_corr"), code=(a.get("regular") or {}).get("code", m.get("code", "")))


def bar(value, target, label):
    pct = max(0, min(100, 100 * value / target if target else 0))
    return (f'<div class="metric"><div class="lbl">{label}</div><div class="val">{value} / {target}</div>'
            f'<div class="bar"><span style="width:{pct:.0f}%"></span></div></div>')


def official_pyramids(brain):
    """BRAIN's own pyramid counts and theme multipliers (endpoints found in Alpha Harness)."""
    today = et_today()
    q_start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
    try:
        mult = brain.request("GET", f"{API}/users/self/activities/pyramid-multipliers").json().get("pyramids", [])
        cnt = brain.request("GET", f"{API}/users/self/activities/pyramid-alphas",
                            params={"startDate": q_start.isoformat(), "endDate": today.isoformat()}
                            ).json().get("pyramids", [])
    except Exception as e:
        return f'<div class="note">Could not read pyramids from BRAIN ({esc(str(e)[:80])}).</div>'
    key = lambda x: ((x.get("category") or {}).get("id"), x.get("region"), int(x.get("delay", 1)))
    counts = {key(x): x.get("alphaCount", 0) for x in cnt}
    rows = [(key(x), x.get("multiplier") or 1, counts.get(key(x), 0)) for x in mult if key(x)[0]]
    done = sum(1 for _, _, n in rows if n >= 3)
    started = sorted((r for r in rows if 0 < r[2] < 3), key=lambda r: (-r[2], -r[1]))
    fresh = sorted((r for r in rows if r[2] == 0), key=lambda r: -r[1])[:12]
    cell = lambda r: f'<span class="chip">{esc(r[0][1])}-D{r[0][2]}-{esc(r[0][0])}: {r[2]}/3 &times;{r[1]}</span>'
    return (f'<div class="note"><b>Official count: {done} completed pyramids this quarter.</b> '
            f'Finish started ones first (each needs 3 alphas), then the highest multipliers.</div>'
            f'<div><b>Started:</b> {"".join(map(cell, started)) or "none"}</div>'
            f'<div><b>Best new (highest multiplier):</b> {"".join(map(cell, fresh))}</div>')


def osmosis_plan(subs):
    scopes = Counter("-".join(s["pyramid"].split("-")[:2]) for s in subs if s["pyramid"] and not s["pyramid"].startswith("?"))
    rows = "".join(f'<tr><td>{esc(sc)}</td><td>{n}</td><td>{"ready: give 10,000 pts to each of 10 alphas" if n >= 10 else f"needs {10 - n} more alphas"}</td></tr>'
                   for sc, n in scopes.most_common())
    ready = sum(1 for n in scopes.values() if n >= 10)
    return (f'<table><tr><th>Scope</th><th>Submitted alphas</th><th>Osmosis</th></tr>{rows}</table>'
            f'<div class="note">{ready}/3 scopes ready. Allocation locks Sunday 23:59 EST; allocate in Alphas &rsaquo; '
            f'Submitted &rsaquo; Osmosis Points, then use "Osmosis Scale".</div>')


def near_misses(days=7, n=12):
    if not os.path.exists(bi.CSV_FILE):
        return '<tr><td colspan="6">No results yet.</td></tr>'
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    best = {}
    for r in csv.DictReader(open(bi.CSV_FILE)):
        try:
            sh = float(r["sharpe"] or "nan")
        except ValueError:
            continue
        if r["time"][:10] < cutoff or not sh > 0:
            continue
        if r["idea"] not in best or sh > float(best[r["idea"]]["sharpe"]):
            best[r["idea"]] = r
    rows = sorted(best.values(), key=lambda r: -float(r["sharpe"]))[:n]
    link = "https://platform.worldquantbrain.com/alpha/"
    return "".join(
        f'<tr><td>{r["idea"]}</td><td><a href="{link}{r["alpha_id"]}">{r["alpha_id"]}</a></td>'
        f'<td>{float(r["sharpe"]):.2f}</td><td>{r["fitness"]}</td><td>{r["turnover"]}%</td>'
        f'<td>{r["fails"] or "check pending"}</td></tr>' for r in rows) or '<tr><td colspan="6">No positive results yet.</td></tr>'


def build_dashboard(subs, picks, sims, official=""):
    today = et_today()
    week_start = today - timedelta(days=today.weekday())
    q_start = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
    m_start = today.replace(day=1)
    since = date.fromisoformat(CONSULTANT_SINCE)
    today_subs = [s for s in subs if s["day"] == today]
    week_sims = sum(n for d, n in sims.items() if d >= week_start.isoformat())
    cons = [s for s in subs if s["day"] and s["day"] >= since]
    quarter = [s for s in cons if s["day"] >= q_start]
    sub_days_q = len({s["day"] for s in quarter})
    pyr_q = Counter(s["pyramid"] for s in quarter)
    complete = [p for p, n in pyr_q.items() if n >= 3 and not p.endswith("-?")]
    month = [s for s in subs if s["day"] and s["day"] >= m_start]
    per_day = Counter(s["day"] for s in month)
    limited = sum(min(DAILY_LIMIT, n) for n in per_day.values())
    fits = [s["fitness"] for s in month if s["fitness"] is not None]
    prods = [s["prod"] for s in month if s["prod"] is not None]
    recent = sorted(subs, key=lambda s: s["day"] or date.min, reverse=True)[:20]
    runs = [json.loads(line) for line in open(bi.RUNS_FILE)] if os.path.exists(bi.RUNS_FILE) else []
    today_runs = [r for r in runs if r["time"][:10] == date.today().isoformat()]
    near_html = near_misses()
    fails = Counter()
    for r in today_runs:
        fails.update(r.get("fails", {}))
    pays = json.load(open(EARNINGS)).get("payments", []) if os.path.exists(EARNINGS) else []
    paid = sum(p.get("usd", 0) for p in pays)
    esc = html.escape

    picked = {name for name, _ in picks}
    picks_html = "".join(
        f'<tr><td>{esc(name)}</td><td>{esc(f[3])}</td><td><a href="{PLATFORM}/alpha/{m.group(1)}" target="_blank">'
        f'{m.group(1)}</a></td><td>{f[1]}</td><td>{f[4] if f[4] is not None else "-"}</td><td>{esc(f[0])}</td></tr>'
        for name, f in picks for m in [re.search(r"alpha/(\w+)", f[2])] if m)
    picks_html += "".join(f'<tr><td>{esc(n)}</td><td colspan="5"><b>missing today</b> - no passing alpha yet</td></tr>'
                          for n, _ in CRITERIA if n not in picked)
    subs_html = "".join(
        f'<tr><td>{s["day"]}</td><td><a href="{PLATFORM}/alpha/{s["id"]}" target="_blank">{s["id"]}</a></td>'
        f'<td>{esc(s["pyramid"])}</td><td>{esc(s["kind"])}</td><td>{s["sharpe"]}</td><td>{s["fitness"]}</td>'
        f'<td>{s["turnover"]}</td><td>{s["prod"] if s["prod"] is not None else "-"}</td></tr>' for s in recent)
    fail_html = "".join(f'<tr><td>{esc(k)}</td><td>{n}</td><td>{esc(FIX_TIPS.get(k, ""))}</td></tr>'
                        for k, n in fails.most_common(8)) or \
        f'<tr><td colspan="3">{"No failures recorded today." if today_runs else "No run today yet."}</td></tr>'
    pyr_html = "".join(f'<span class="chip {"done" if n >= 3 else ""}">{esc(p)}: {n}/3</span>'
                       for p, n in sorted(pyr_q.items(), key=lambda x: -x[1])) or "none yet"
    div_html = ", ".join(f"{k}: {v}" for k, v in Counter(s["region"] for s in recent).most_common()) or "-"
    pay_html = "".join(f'<tr><td>{esc(p.get("date", ""))}</td><td>${p.get("usd", 0):.2f}</td>'
                       f'<td>{esc(p.get("note", ""))}</td></tr>' for p in pays) or \
        '<tr><td colspan="3">Add payments to results/earnings.json (see the top of daily.py).</td></tr>'
    run_line = (f"{sum(r['sims'] for r in today_runs)} simulations, {sum(r['finalists'] for r in today_runs)} "
                f"finalists, {sum(r['errors'] for r in today_runs)} errors today") if today_runs else "no run today"

    page = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>WQ Daily Dashboard</title><style>
:root{{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--mute:#6b7280;--acc:#2563eb;--ok:#16a34a;--line:#e5e7eb}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0f1420;--card:#171e2d;--ink:#e6e9ef;--mute:#9aa3b2;--acc:#60a5fa;--ok:#4ade80;--line:#273044}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:16px}} h1{{font-size:22px;margin:4px 0 2px}} h2{{font-size:15px;margin:0 0 10px}}
.sub{{color:var(--mute);margin-bottom:14px}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-bottom:12px}}
.metric .lbl{{color:var(--mute);font-size:12px}} .metric .val{{font-size:20px;font-weight:600}}
.bar{{height:8px;background:var(--line);border-radius:6px;overflow:hidden;margin-top:6px}} .bar span{{display:block;height:100%;background:var(--acc)}}
table{{width:100%;border-collapse:collapse;font-size:13px}} td,th{{text-align:left;padding:6px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--mute);font-weight:500}} a{{color:var(--acc)}} .chip{{display:inline-block;padding:3px 8px;margin:2px;border-radius:999px;border:1px solid var(--line);font-size:12px}}
.chip.done{{border-color:var(--ok);color:var(--ok)}} .scroll{{overflow-x:auto}} .note{{color:var(--mute);font-size:12px}}
</style></head><body><main>
<h1>WorldQuant daily dashboard</h1><div class="sub">BRAIN day {today} (US Eastern) &middot; last run: {esc(run_line)} &middot; generated {datetime.now():%Y-%m-%d %H:%M}</div>
<div class="grid">
<div class="card">{bar(len(today_subs), DAILY_LIMIT, "Submitted today (Daily Limit that counts for pay)")}</div>
<div class="card">{bar(week_sims, WEEKLY_SIMS, f"Simulations this week (since {week_start}, via script)")}</div>
<div class="card">{bar(len(subs), TARGET_ALPHAS, "Total submitted alphas (SuperAlphas unlock at 100)")}</div>
<div class="card">{bar(sub_days_q, 5, "Submission days this quarter (quarterly-pay eligibility)")}</div>
<div class="card">{bar(len(quarter), EXPERT_SIGNALS, "Genius signals this quarter (Expert)")}</div>
<div class="card">{bar(len(complete), EXPERT_PYRAMIDS, "Completed pyramids this quarter (3 alphas each)")}</div>
</div>
<div class="card"><h2>Today's plan: one alpha per criterion ({len(picks)}/{DAILY_TARGET}; first {DAILY_LIMIT} count for pay)</h2><div class="scroll"><table>
<tr><th>Criterion</th><th>Pyramid</th><th>Alpha</th><th>Sharpe</th><th>Prod corr</th><th>Idea</th></tr>{picks_html}</table></div>
<div class="note">Each pick needs: Check Submission clean &middot; Power Pool: tag PowerPoolSelected + description &middot; CHN picks are regular alphas for the China competition (10 needed by Jan 3).</div></div>
<div class="card"><h2>Closest to passing (last 7 days, best per idea)</h2><div class="scroll"><table>
<tr><th>Idea</th><th>Alpha</th><th>Sharpe</th><th>Fitness</th><th>Turnover</th><th>Still failing</th></tr>{near_html}</table></div>
<div class="note">Not submittable yet. Use these to decide which idea to improve; CHN needs Sharpe 2.08, returns 8%, fitness 1.0.</div></div>
<div class="card"><h2>Pyramids (from BRAIN, this quarter)</h2>{official}</div>
<div class="card"><h2>Osmosis readiness (min 3 scopes &times; 10 alphas &times; 100k points)</h2>{osmosis_plan(subs)}</div>
<div class="card"><h2>Pyramids this quarter (consultant submissions)</h2>{pyr_html}
<div class="note">Expert needs {EXPERT_PYRAMIDS} pyramids &times; 3 alphas. Aim new submissions at pyramids below 3.</div></div>
<div class="card"><h2>What failed today and how to fix it</h2><div class="scroll"><table><tr><th>Test</th><th>Count</th><th>Fix</th></tr>{fail_html}</table></div></div>
<div class="card"><h2>Recent submissions</h2><div class="scroll"><table>
<tr><th>Day</th><th>Alpha</th><th>Pyramid</th><th>Type</th><th>Sharpe</th><th>Fitness</th><th>Turnover %</th><th>Prod corr</th></tr>{subs_html}</table></div>
<div class="note">Regions in the last 20: {esc(div_html)}</div></div>
<div class="card"><h2>Base fee inputs (India Base Fee Calculation, Jan-2022 agreement)</h2><table>
<tr><td>Tier</td><td>{"Tier 1 (1+ qualifying alpha this month) - eligible, up to USD 3,500/month" if month else "Tier 2 - submit 1 alpha this month to qualify"}</td></tr>
<tr><td>Quantity factor input</td><td>Limited submission count this month: {limited} (only the first 4 alphas + 1 SuperAlpha per day count)</td></tr>
<tr><td>Quality factor inputs</td><td>avg fitness {round(sum(fits) / len(fits), 2) if fits else "-"} &middot; avg prod corr {round(sum(prods) / len(prods), 2) if prods else "-"} (lower is better) &middot; regions used: {esc(", ".join(sorted({s["region"] for s in month})) or "-")} &middot; themes/multipliers add on top</td></tr>
<tr><td>Value factor inputs</td><td>diversity: {len({s["pyramid"] for s in recent})} pyramids in the last {len(recent)} submissions; uniqueness = low prod/self correlation</td></tr>
<tr><td>Self-growth</td><td>beat your own past quantity and quality each period</td></tr>
</table><div class="note">WorldQuant does not publish the functions f(...), so exact daily dollars can't be computed here - the page tracks the inputs. Recorded payments: <b>${paid:.2f}</b></div>
<div class="scroll"><table><tr><th>Date</th><th>USD</th><th>Note</th></tr>{pay_html}</table></div></div>
</main></body></html>"""
    with open(DASHBOARD, "w") as f:
        f.write(page)
    return DASHBOARD


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="batches to run, optionally with budgets: chn,asi=300 "
                    f"(batches: {', '.join(BATCHES)}; default all: {', '.join(DEFAULT_ORDER)})")
    ap.add_argument("--scale", type=float, default=1.0, help="multiply every default batch budget, e.g. 1.5")
    ap.add_argument("--dashboard", action="store_true", help="only rebuild the dashboard")
    args = ap.parse_args()
    os.makedirs(bi.RESULTS, exist_ok=True)
    brain = Brain(*credentials())
    picks = []
    if not args.dashboard:
        plan = parse_only(args.only, args.scale)
        bi.log("Plan: " + ", ".join(f"{n} {b}" for n, b in plan) + f"  (total {sum(b for _, b in plan)} simulations)")
        picks = pick_today(simulate(brain, plan))
        if picks:
            bi.log(f"\n=== TODAY'S {len(picks)} PICKS (submit the first 4: they count for pay; "
                   f"at most {bi.PP_DAILY} pure Power Pool a day) ===")
            for name, f in picks:
                bi.log(f"[{name} | {f[3]}]\n{f[2]}")
        saved = json.load(open(PICKS_FILE)) if os.path.exists(PICKS_FILE) else {}
        saved[et_today().isoformat()] = [[name, list(f)] for name, f in picks]
        json.dump(saved, open(PICKS_FILE, "w"))
    elif os.path.exists(PICKS_FILE):      # dashboard only: show today's saved picks
        picks = [(n, tuple(f)) for n, f in json.load(open(PICKS_FILE)).get(et_today().isoformat(), [])]
    meta = json.load(open(bi.META_FILE)) if os.path.exists(bi.META_FILE) else {}
    subs = [describe(a, meta) for a in submitted(brain)]
    path = build_dashboard(subs, picks, sims_by_day(), official_pyramids(brain))
    bi.log(f"\nDashboard: {os.path.abspath(path)}")
    try:
        webbrowser.open("file://" + os.path.abspath(path))
    except Exception:
        pass
    os._exit(0)


if __name__ == "__main__":
    main()
