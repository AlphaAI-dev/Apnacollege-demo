#!/usr/bin/env python3
"""
Consultant alpha engine (v4): tests the ideas written in ideas.py, the way the
consultant guidelines ask, and never submits anything.

For every idea it:
  1. PROBE    runs each implementation once with its first settings (TOP3000).
  2. EXPLORE  if the probe shows a signal (|Sharpe| >= 1.0), runs simple variations:
              the idea's windows, groups, neutralizations and decays (max 24 per line).
  3. ROBUST   an alpha that clears Sharpe 1.58 / fitness 1.0 with no failed test is
              re-run on the next smaller universe (TOP3000 -> TOP1000); it must keep
              70% of its Sharpe, so the signal isn't living only in small stocks.
  4. CHECK    survivors get BRAIN's own Check Submission (prod-correlation, IS ladder
              or 2-year Sharpe, sub-universe, weight). Rate-limited to 20 an hour.
Every alpha that passes all of that is written to results/finalists.txt with its
Power Pool description (Idea / Rationale for data / Rationale for operators).

Speed: multi-simulation, 8 batches of up to 10 alphas at once. Exact duplicates are
never simulated twice (results/sim_cache.json), and it stops before the daily
simulation limit (X-Ratelimit-Remaining).

Usage:
    python3 brain_ideas.py --dry                  # show what would be simulated, no login
    python3 brain_ideas.py                        # run every idea in ideas.py
    python3 brain_ideas.py --ideas pead_surprise,analyst_consensus --max-sims 300
"""
import argparse
import csv
import hashlib
import itertools
import json
import os
import re
import threading
import time
from collections import Counter, deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime

from brain_search import API, PLATFORM, Brain, credentials
from ideas import IDEAS

RESULTS = "results"
CACHE_FILE = f"{RESULTS}/sim_cache.json"
LOG_FILE = f"{RESULTS}/ideas_log.txt"
CSV_FILE = f"{RESULTS}/ideas_all.csv"
CHECKS_FILE = f"{RESULTS}/checks.json"
META_FILE = f"{RESULTS}/alpha_meta.json"     # per-alpha pyramid/idea info, read by daily.py
RUNS_FILE = f"{RESULTS}/runs.jsonl"          # one summary line per run, read by daily.py   # Check Submission answers, so no alpha is checked twice
FINAL_FILE = f"{RESULTS}/finalists.txt"

MULTI, BATCH = 8, 10            # consultant limit: 8 multi-simulations x 10 alphas
PROBE_SHARPE = 1.0              # signal a probe needs before its idea is explored
PP_SHARPE, PP_OPS, PP_FIELDS = 1.0, 8, 3
PP_REGIONS = {"USA", "EUR", "ASI", "GLB"}
RISK_NEUT_REGIONS = {"USA", "EUR", "ASI", "GLB", "CHN"}
NO_FLIP = {"CHN", "KOR", "TWN"}  # short-selling limits: -1 * alpha is NOT the opposite bet there (BRAIN docs)
# BRAIN Learn "Neutralization": recommended settings neutralization per dataset category
NEUT_BY_CATEGORY = {
    "fundamental": ["INDUSTRY"], "analyst": ["INDUSTRY"], "earnings": ["INDUSTRY"],
    "shortinterest": ["INDUSTRY"], "news": ["SUBINDUSTRY"], "option": ["MARKET", "SECTOR"],
    "pv": ["MARKET", "SECTOR"], "socialmedia": ["INDUSTRY", "SUBINDUSTRY"],
    "insiders": ["INDUSTRY", "SUBINDUSTRY"], "sentiment": ["INDUSTRY", "SUBINDUSTRY"],
    "institutions": ["SECTOR", "INDUSTRY"], "macro": ["MARKET", "SECTOR", "INDUSTRY"],
    "model": ["INDUSTRY", "SUBINDUSTRY", "SECTOR"],
}
CHN_MAX_TURNOVER = 30            # above this China costs dominate: do not spend variations on it


def pp_blocking(fails):
    """Failed tests that also block a Power Pool alpha (Sharpe/fitness/ladder cutoffs don't apply to it)."""
    # Power Pool ignores: Sharpe/fitness/ladder cutoffs and correlation with alphas OUTSIDE
    # the Power Pool (SELF_ / PROD_CORRELATION). It still needs sub-universe, robust-universe, turnover,
    # weight and POWER_POOL_CORRELATION.
    out = []
    for x in fails:
        if "SUB_UNIVERSE" in x or "ROBUST_UNIVERSE" in x or "JPN" in x:   # ASI: Japan robustness applies too
            out.append(x)
        elif x in ("SELF_CORRELATION", "PROD_CORRELATION") or re.search(r"SHARPE|FITNESS|LADDER", x):
            continue
        else:
            out.append(x)
    return out
SHARPE_MIN, FITNESS_MIN = 1.58, 1.0   # consultant Delay-1 cutoffs
ROBUST_RATIO = 0.7
MAX_VARIANTS = 24
MAX_EXPLORE = 16                # new variation simulations per idea per run: leaves budget for other datasets
CHECKS_PER_HOUR = 20
DAILY_QUOTA = 4                 # BRAIN: "Alpha submissions ... below quota of 4" per day
QUOTA_FLOOR = 10                # stop sending when this few simulations are left today
MAXTRADE_ON = {"ASI", "JPN", "HKG", "KOR", "TWN"}
SMALLER = {"TOP3000": "TOP1000", "TOP2000": "TOP1000", "TOP1000": "TOP500", "TOP2500": "TOP1200"}
NOT_COUNTED = {"ts_backfill", "group_backfill"}

log_lock = threading.Lock()

# Regions BRAIN uses everywhere; others (JPN, IND, KOR, ...) are read from the account's settings.
KNOWN_REGIONS = {"USA", "EUR", "ASI", "GLB", "CHN"}
DEFAULT_UNIVERSE = {"USA": "TOP3000", "EUR": "TOP2500", "ASI": "MINVOL1M", "GLB": "TOP3000",
                    "CHN": "TOP2000U", "AMR": "TOP600"}
PP_DAILY = 2                    # BRAIN notice: Power Pool quota is now 2 pure Power Pool alphas a day
_OPTIONS = {}


def region_options(brain):
    """{region: [universes]} this account may simulate (EQUITY, from OPTIONS /simulations); {} if unreadable."""
    if "regions" in _OPTIONS:
        return _OPTIONS["regions"]
    out = {}
    try:
        r = brain.request("OPTIONS", f"{API}/simulations")
        ch = r.json()["actions"]["POST"]["settings"]["children"]
        uni = ch["universe"]["choices"]["instrumentType"]["EQUITY"]["region"]
        for reg, items in uni.items():
            out[reg] = [x.get("value") if isinstance(x, dict) else x for x in items]
    except Exception as e:
        log(f"  (could not read the region list from BRAIN: {type(e).__name__}; using defaults)")
    _OPTIONS["regions"] = out
    return out


def submitted_ids(brain):
    """IDs of alphas already submitted (read once per run), so they are never recommended again."""
    if "submitted" not in _OPTIONS:
        try:
            _OPTIONS["submitted"] = {a.get("id") for a in brain.submitted_alphas()}
        except Exception:
            _OPTIONS["submitted"] = set()
    return _OPTIONS["submitted"]


def pick_universe(brain, region):
    """Largest universe of a region: the default for known regions, else the biggest TOPn offered."""
    opts = region_options(brain)
    if region in DEFAULT_UNIVERSE and (not opts or DEFAULT_UNIVERSE[region] in opts.get(region, [])):
        return DEFAULT_UNIVERSE[region]
    unis = opts.get(region) or []
    if not unis:
        return None
    sized = [(int(m.group(1)), u) for u in unis for m in [re.match(r"TOP(\d+)$", u)] if m]
    return max(sized)[1] if sized else unis[0]


def log(msg=""):
    print(msg, flush=True)
    with log_lock, open(LOG_FILE, "a") as f:
        f.write(msg + "\n")


def count_ops(code):
    """Operators as BRAIN counts them: calls + arithmetic signs; backfills are free."""
    calls = [m for m in re.findall(r"\b([a-z_][a-z0-9_]*)\s*\(", code) if m not in NOT_COUNTED]
    return len(calls) + len(re.findall(r"[-+*/<>?]", code))


def _calls(code):
    """(operator, last argument) for each call in an expression, e.g. ('ts_mean', '20')."""
    out = []
    for m in re.finditer(r"\b([a-z_][a-z0-9_]*)\(", code):
        depth, i, start, args = 1, m.end(), m.end(), []
        while i < len(code) and depth:
            ch = code[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 1:
                args.append(code[start:i]); start = i + 1
            i += 1
        args.append(code[start:i - 1])
        out.append((m.group(1), args[-1].strip() if len(args) > 1 else ""))
    return out


OP_TEXT = {
    "ts_backfill": "ts_backfill (time-series) fills missing values with the last value seen in the past {a} days",
    "ts_mean": "ts_mean (time-series) averages it over the past {a} days",
    "ts_delta": "ts_delta (time-series) takes its change over the past {a} days",
    "ts_sum": "ts_sum (time-series) adds it up over the past {a} days",
    "ts_std_dev": "ts_std_dev (time-series) measures its volatility over the past {a} days",
    "ts_decay_linear": "ts_decay_linear (time-series) takes a linearly decaying average over {a} days",
    "group_rank": "group_rank (cross-sectional) ranks stocks within each {a} group, so the bet is neutral to that grouping",
    "rank": "rank (cross-sectional) ranks all stocks from 0 to 1",
    "vec_avg": "vec_avg averages the vector field's values for each stock and day",
    "zscore": "zscore (cross-sectional) standardises across stocks",
}


def explain(c):
    steps = []
    for op, a in reversed(_calls(c["code"])):          # innermost first
        t = OP_TEXT.get(op)
        if t and t.format(a=a) not in steps:
            steps.append(t.format(a=a))
    direction = ("goes long stocks with LOW values and short stocks with HIGH values (sign reversed)"
                 if c.get("sign", 1) < 0 or c["code"].lstrip().startswith("-") else
                 "goes long stocks with HIGH values and short stocks with LOW values")
    return (f" Steps: {'; '.join(steps)}. Settings: {c['neut'].title()} neutralization, decay {c['decay']}, "
            f"universe {c['universe']}. Direction: the alpha {direction}.")


def description(idea):
    return (f"Idea: {idea['idea']}\nRationale for data used: {idea['data']}\n"
            f"Rationale for operators used: {idea['ops']}")


def make(idea, fi, ei, d, grp, neut, decay, sign=1, universe=None, stage=1, parent=None):
    fs = idea["fieldsets"][fi]
    code = idea["exprs"][ei].format(**fs, d=d, G=grp)
    if sign < 0:
        code = f"-1 * ({code})"
    return dict(idea=idea["name"], line=(idea["name"], fi, ei), fi=fi, ei=ei, d=d, grp=grp, neut=neut,
                decay=decay, sign=sign, stage=stage, parent=parent, code=code,
                region=idea["region"], delay=idea.get("delay", 1), universe=universe or idea["universe"],
                fields=sorted(set(fs.values())))


def payload(c):
    s = {"instrumentType": "EQUITY", "region": c["region"], "universe": c["universe"], "delay": c.get("delay", 1),
         "decay": c["decay"], "neutralization": c["neut"], "truncation": 0.08, "pasteurization": "ON",
         "unitHandling": "VERIFY", "nanHandling": "OFF", "language": "FASTEXPR", "visualization": False}
    if c["region"] in MAXTRADE_ON:
        s["maxTrade"] = "ON"
    return {"type": "REGULAR", "settings": s, "regular": c["code"]}


def key(c):
    return hashlib.sha256(json.dumps(payload(c), sort_keys=True).encode()).hexdigest()


class Engine:
    def __init__(self, brain, ideas, max_sims, target="both"):
        os.makedirs(RESULTS, exist_ok=True)
        self.target = target
        self.brain, self.ideas, self.max_sims = brain, {i["name"]: i for i in ideas}, max_sims
        self.cache = json.load(open(CACHE_FILE)) if os.path.exists(CACHE_FILE) else {}
        self.queue, self.queued, self.bad_lines = deque(), set(), set()
        self.idea_errors, self.bad_ideas = Counter(), set()
        self.explore_n = Counter()
        self.fingerprints = set()     # (idea, sharpe, fitness, turnover): same data under another field name
        self.check_wait, self.check_times, self.checked = deque(), deque(), set()
        self.sent, self.remaining, self.finalists, self.best = 0, None, [], {}
        self.check_done = json.load(open(CHECKS_FILE)) if os.path.exists(CHECKS_FILE) else {}
        self.check_fails = {}
        self.meta = json.load(open(META_FILE)) if os.path.exists(META_FILE) else {}
        self.fail_counts, self.n_errors, self.n_new = {}, 0, 0
        self.single_gate = threading.Semaphore(3)

    # ---------- queueing ----------
    def enqueue(self, c):
        k = key(c)
        if (c["line"] in self.bad_lines or c["line"][:2] in self.bad_lines or k in self.queued
                or c["idea"] in self.bad_ideas):
            return
        self.queued.add(k)
        if k in self.cache:                     # simulated before: reuse, don't spend a simulation
            self.handle(c, self.cache[k], cached=True)
        else:
            if c["stage"] > 1:                  # variations of promising signals jump the queue
                if self.explore_n[c["idea"]] >= MAX_EXPLORE:
                    return                      # enough variations of this idea: budget goes to the others
                self.explore_n[c["idea"]] += 1
                self.queue.appendleft(c)
            else:
                self.queue.append(c)

    def resolve_dataset(self, idea):
        """Dataset ideas: read the dataset's fields (MATRIX type, decent coverage) from the Data API."""
        params = {"dataset.id": idea["dataset"], "region": idea["region"], "delay": idea.get("delay", 1),
                  "universe": idea["universe"], "instrumentType": "EQUITY", "limit": 50, "offset": 0}
        rows = []
        while True:
            r = self.brain.request("GET", f"{API}/data-fields", params=params)
            page = r.json().get("results", []) if r.ok else []
            rows += page
            if len(page) < 50:
                break
            params["offset"] += 50
        rows = [f for f in rows if f.get("type") in ("MATRIX", "VECTOR") and (f.get("coverage") or 0) >= idea.get("min_coverage", 0.2)
                and (f.get("dateCoverage") is None or f["dateCoverage"] >= 0.8)    # need ~10 years of history
                and not re.search(r"(_name|_id|_date|_code|isin|cusip|sedol|ticker|timestamp|currency|_ccy)$", f["id"])]
        expr = lambda f: f["id"] if f.get("type") == "MATRIX" else f"vec_avg({f['id']})"
        if idea.get("fast_d1"):
            # Fast D1 docs: delta between the overnight (_fast_d1) field and its regular D1 twin
            base = {f["id"]: f for f in rows if not f["id"].endswith("_fast_d1")}
            pairs = [(f, base[f["id"][:-8]]) for f in rows
                     if f["id"].endswith("_fast_d1") and f["id"][:-8] in base]
            pairs.sort(key=lambda p: -(p[0].get("coverage") or 0))
            pairs = pairs[:idea.get("max_fields", 8)]
            idea["fieldsets"] = [{"X": expr(a), "Y": expr(b)} for a, b in pairs]
            idea["field_desc"] = {expr(a): (a.get("description") or "").strip() for a, _ in pairs}
            log(f"  {idea['name']}: {len(pairs)} fast_d1 / D1 field pairs in {idea['dataset']}")
            return
        if idea.get("unused_only"):     # webinar: single-dataset Alphas on unused fields earn 3X and are uncrowded
            rows = [f for f in rows if not f.get("alphaCount")]
        rows.sort(key=lambda f: (f.get("type") != "MATRIX", -(f.get("coverage") or 0)))
        rows = rows[:idea.get("max_fields", 10)]
        # VECTOR fields hold several values per stock per day: vec_avg turns them into one number
        expr = lambda f: f["id"] if f.get("type") == "MATRIX" else f"vec_avg({f['id']})"
        idea["fieldsets"] = [{"X": expr(f)} for f in rows]
        idea["field_desc"] = {expr(f): (f.get("description") or "").strip() for f in rows}
        log(f"  {idea['name']}: {len(rows)} usable fields in {idea['dataset']}"
            + ("" if rows else " - none (vector-only, low coverage, or no access): skipped"))

    def expand_auto(self, idea):
        """dataset="AUTO": pick the least-crowded, highest-value datasets of a region from the Data API."""
        params = {"region": idea["region"], "delay": idea.get("delay", 1), "universe": idea["universe"],
                  "instrumentType": "EQUITY", "limit": 50, "offset": 0}
        sets = []
        while True:
            r = self.brain.request("GET", f"{API}/data-sets", params=params)
            page = r.json().get("results", []) if r.ok else []
            sets += page
            if len(page) < 50 or params["offset"] > 1000:
                break
            params["offset"] += 50
        cats = idea.get("categories")
        sets = [d for d in sets if (d.get("alphaCount") or 0) < idea.get("max_alphas", 1000)
                and (d.get("alphaCount") or 0) >= idea.get("min_alphas", 0)
                and (d.get("category") or {}).get("id") not in ("pv", "imbalance")
                and (not cats or (d.get("category") or {}).get("id") in cats)
                and d["id"] not in idea.get("exclude", ())]
        if idea.get("popular"):     # proven datasets: many alphas exist, so signals are known to be there
            sets.sort(key=lambda d: -(d.get("alphaCount") or 0))
            seen, picked = set(), []
            for d in sets:          # one dataset per category first = more pyramids
                cat = (d.get("category") or {}).get("id")
                if cat not in seen:
                    seen.add(cat)
                    picked.append(d)
            sets = picked + [d for d in sets if d not in picked]
        else:
            sets.sort(key=lambda d: (-(d.get("valueScore") or 0), d.get("alphaCount") or 0))
        out = []
        for d in sets[:idea.get("n_datasets", 8)]:
            cat = (d.get("category") or {}).get("id", idea["category"])
            neut = idea["neutral"] if idea.get("keep_neutral") else NEUT_BY_CATEGORY.get(cat, idea["neutral"])
            sub = dict(idea, name=f"{idea['name']}:{d['id']}", dataset=d["id"], neutral=neut,
                       category=(d.get("category") or {}).get("id", idea["category"]),
                       idea=f"{idea['idea']} Dataset: {d.get('name')} ({d['id']}). {(d.get('description') or '')[:200]}",
                       data=f"{d['id']} - {d.get('name')}: {(d.get('description') or '')[:200]}")
            out.append(sub)
        log(f"  {idea['name']}: picked {len(out)} datasets in {idea['region']}: {', '.join(x['dataset'] for x in out)}")
        return out

    def probes(self):
        for name, idea in list(self.ideas.items()):
            if idea.get("universe") == "AUTO":
                u = pick_universe(self.brain, idea["region"])
                if not u:
                    log(f"  {name}: region {idea['region']} is not available on your account - skipped")
                    del self.ideas[name]
                    continue
                idea["universe"] = u
        expanded = {}
        for idea in self.ideas.values():
            for sub in (self.expand_auto(idea) if idea.get("dataset") == "AUTO" else [idea]):
                expanded[sub["name"]] = sub
        self.ideas = expanded
        for idea in self.ideas.values():
            if idea.get("dataset"):
                self.resolve_dataset(idea)
            for fi, ei in itertools.product(range(len(idea["fieldsets"])), range(len(idea["exprs"]))):
                self.enqueue(make(idea, fi, ei, idea["windows"][0], idea["groups"][0],
                                  idea["neutral"][0], idea["decays"][0]))

    def explore(self, c, sign, universe=None):
        idea = self.ideas[c["idea"]]
        base = (c["d"], c["grp"], c["neut"], c["decay"])
        combos = list(itertools.product(idea["windows"], idea["groups"], idea["neutral"], idea["decays"]))
        combos.sort(key=lambda x: sum(a != b for a, b in zip(x, base)))   # one change at a time first
        for d, grp, neut, decay in combos[:8 if universe else MAX_VARIANTS]:
            if sign > 0 and (d, grp, neut, decay) == base and not universe:
                continue
            self.enqueue(make(idea, c["fi"], c["ei"], d, grp, neut, decay, sign=sign, stage=2,
                              universe=universe))

    # ---------- simulation ----------
    def take_batch(self):
        while self.queue and self.queue[0]["idea"] in self.bad_ideas:
            self.queue.popleft()                # idea gave up after repeated errors: don't waste sims
        if not self.queue:
            return []
        first = self.queue.popleft()
        batch, rest = [first], deque()
        while self.queue and len(batch) < BATCH:
            c = self.queue.popleft()
            if c["idea"] in self.bad_ideas:
                continue
            same = c["region"] == first["region"] and c.get("delay", 1) == first.get("delay", 1)
            (batch if same else rest).append(c)
        self.queue.extendleft(reversed(rest))
        return batch

    def run_batch(self, batch):
        b = self.brain
        if len(batch) > 1 and b.multi_ok:
            r = b.request("POST", f"{API}/simulations", json=[payload(c) for c in batch])
            self.note_quota(r)
            if "Location" in r.headers:
                parent = b.wait(r.headers["Location"]).json()
                kids = parent.get("children") or []
                if kids:
                    return [self.finish(b.wait(f"{API}/simulations/{k}").json()) for k in kids]
                return [dict(error=parent.get("message") or parent.get("status") or "multi-sim failed")] * len(batch)
            if r.status_code == 403:
                b.multi_ok = False
                log("Multi-simulation refused (403): running single simulations, 3 at a time.")
        rows = []
        for c in batch:
            with self.single_gate:
                r = b.request("POST", f"{API}/simulations", json=payload(c))
                self.note_quota(r)
                if "Location" not in r.headers:
                    rows.append(dict(error=f"{r.status_code} {r.text[:200]}"))
                    continue
                rows.append(self.finish(b.wait(r.headers["Location"]).json()))
        return rows

    def note_quota(self, r):
        left = r.headers.get("X-Ratelimit-Remaining") or r.headers.get("x-ratelimit-remaining")
        if left is not None:
            self.remaining = int(float(left))

    def finish(self, result):
        if "alpha" not in result:
            return dict(error=result.get("message") or result.get("status") or str(result)[:200])
        aid = result["alpha"]
        for _ in range(6):     # test results can lag the simulation by a few seconds
            a = self.brain.request("GET", f"{API}/alphas/{aid}").json()
            st = a.get("is", {})
            if not any(c.get("result") == "PENDING" and "CORRELATION" not in (c.get("name") or "")
                       for c in st.get("checks", [])):
                break
            time.sleep(5)
        checks = {c.get("name"): c.get("result") for c in st.get("checks", [])}
        pct = lambda v: round(100 * v, 2) if v is not None else None
        inv = (st.get("investabilityConstrained") or {}).get("sharpe")   # proxy for after-cost Sharpe
        return dict(alpha_id=aid, sharpe=st.get("sharpe"), fitness=st.get("fitness"), inv_sharpe=inv,
                    turnover=pct(st.get("turnover")), returns=pct(st.get("returns")),
                    fails=sorted(n for n, v in checks.items() if v == "FAIL"),
                    pending=sorted(n for n, v in checks.items() if v == "PENDING"))

    # ---------- results ----------
    def handle(self, c, row, cached=False):
        tag = "cached " if cached else ""
        if row.get("error"):
            err = " ".join(str(row["error"]).split())[:120]
            if err == "CANCELLED" and not c.get("retried"):
                self.queued.discard(key(c))     # cancelled because a batch-mate failed: try again
                self.enqueue(dict(c, retried=True))
                return
            if re.search(r"unknown variable|data field", err, re.I):
                self.bad_lines.add(c["line"][:2])          # field missing: skip that field set
                err += "  -> this field set is skipped"
            elif re.search(r"unknown|invalid|not found|inaccessible", err, re.I):
                self.bad_lines.add(c["line"])
                err += "  -> this implementation is skipped"
            self.n_errors += 1
            self.idea_errors[c["idea"]] += 1
            if self.idea_errors[c["idea"]] >= 3 and c["idea"] not in self.bad_ideas:
                self.bad_ideas.add(c["idea"])
                err += "  -> 3 errors: idea skipped for this run"
            log(f"  ERROR {c['idea']}: {err}")
            return
        say = (lambda m: None) if cached else log    # results from earlier runs: no repeat lines
        s, f = row.get("sharpe") or 0, row.get("fitness") or 0
        fails = row.get("fails") or []
        if not cached:
            self.n_new += 1
            for x in fails:
                self.fail_counts[x] = self.fail_counts.get(x, 0) + 1
        self.meta[row["alpha_id"]] = dict(idea=c["idea"], region=c["region"], delay=c.get("delay", 1),
                                          pyramid=f"{c['region']}-D{c.get('delay', 1)}-{self.ideas[c['idea']]['category']}",
                                          universe=c["universe"], neut=c["neut"], sharpe=s, fitness=f,
                                          turnover=row.get("turnover"), code=c["code"],
                                          **{k: v for k, v in self.meta.get(row["alpha_id"], {}).items()
                                             if k in ("prod_corr", "kind")})
        stage = {1: "probe", 2: "explore", 3: "robust"}[c["stage"]]
        say(f"  {tag}{stage:7} {c['idea']:18} sh {s:5.2f} fit {f:5.2f} to {row.get('turnover')}%  "
            f"{c['universe']} {c['neut'][:6]} d{c['decay']}  {row['alpha_id']}"
            + (f"  FAIL {' '.join(fails)}" if fails else ""))
        if s > self.best.get(c["idea"], (-9,))[0]:    # code already carries any sign flip
            self.best[c["idea"]] = (s, row["alpha_id"])

        costly = c["region"] == "CHN" and (row.get("turnover") or 0) > CHN_MAX_TURNOVER
        fp = (c["idea"], c["sign"], s, f, row.get("turnover"))
        duplicate = c["stage"] == 1 and fp in self.fingerprints
        self.fingerprints.add(fp)
        short_history = any("DURATION" in x for x in fails)
        if short_history:
            self.bad_lines.add(c["line"][:2])
            say("    data history too short (BRAIN needs 500+ days) - this field is skipped.")
        if duplicate or short_history:
            if duplicate:
                say("    same result as another field (duplicate data) - not explored again.")
        elif c["stage"] == 1 and costly and abs(s) >= PROBE_SHARPE:
            say(f"    {c['idea']}: turnover {row.get('turnover')}% is too high for China's costs (negative both "
                "ways) - not explored; slower versions are tested instead.")
        elif c["stage"] == 1:
            if s >= PROBE_SHARPE:
                if c["region"] in RISK_NEUT_REGIONS:   # first, so the per-idea cap never drops them
                    for rn in ("STATISTICAL", "SLOW_AND_FAST"):
                        self.enqueue(dict(c, neut=rn, stage=2))
                if any("SUB_UNIVERSE" in x for x in fails) and count_ops(c["code"]) <= 6:
                    self.enqueue(dict(c, code=f"({c['code']}) * rank(cap)", stage=2,
                                      fields=sorted(set(c["fields"]) | {"cap"})))
                if c["region"] == "ASI" and any("JPN" in x for x in fails):
                    # theme settings don't fix the Japan test; risk-neutralized versions (queued next) and a
                    # more liquid universe are what passed it
                    say("    fails the Japan test: trying risk-neutralized versions and the MINVOL10M universe.")
                    self.explore(c, c["sign"], universe="MINVOL10M")
                else:
                    self.explore(c, c["sign"])
                if any("SUB_UNIVERSE" in x for x in fails):
                    if SMALLER.get(c["universe"]):
                        say(f"    fails the sub-universe test: also trying it on {SMALLER[c['universe']]} "
                            "and with a large-cap tilt (* rank(cap)).")
                        self.explore(c, c["sign"], universe=SMALLER[c["universe"]])
            elif s <= -1.5 and c["region"] in NO_FLIP and c["sign"] > 0:
                # BRAIN docs: -1 * alpha is not the mirror image here (short-selling limits). A strong negative
                # signal is still worth ONE simulation of the flipped version: BRAIN's own result decides.
                say(f"    {c['idea']}: Sharpe {s}. Flipping is not a mirror image in {c['region']}, so the flipped "
                    "version is simulated once to see what BRAIN says.")
                idea = self.ideas[c["idea"]]
                self.enqueue(dict(make(idea, c["fi"], c["ei"], c["d"], c["grp"], c["neut"], c["decay"], sign=-1),
                                  stage=1))
            elif s <= -PROBE_SHARPE and c["region"] in NO_FLIP:
                say(f"    {c['idea']}: Sharpe {s} - negative, but flipping does not work in {c['region']} "
                    "(short-selling limits); dropped.")
            elif s <= -PROBE_SHARPE:
                say(f"    {c['idea']}: works in REVERSE (Sharpe {s}); exploring the flipped version - "
                    "check the reversed story still makes economic sense before submitting.")
                self.explore(c, -1)
        if c["stage"] == 3:
            p = c["parent"]
            if s >= ROBUST_RATIO * p["row"]["sharpe"]:
                self.queue_check(p)
            else:
                say(f"    not robust: {c['universe']} Sharpe {s} < {ROBUST_RATIO} x {p['row']['sharpe']} - dropped")
            return
        d0 = c.get("delay", 1) == 0                       # Delay-0 cutoffs: Sharpe 2.69, fitness 1.5
        reg_ok = s >= (2.69 if d0 else SHARPE_MIN) and f >= (1.5 if d0 else FITNESS_MIN) and not fails
        if c["region"] not in KNOWN_REGIONS and c["region"] != "AMR":
            reg_ok = s >= 1.2 and f >= 0.7 and not fails      # region cutoffs differ: BRAIN's FAIL list decides
        if c["region"] == "CHN":   # China: Sharpe >= 2.08 / returns >= 8% (D1), 3.5 / 12% (D0); no Power Pool
            reg_ok = (s >= (3.5 if d0 else 2.08) and (row.get("returns") or 0) >= (12 if d0 else 8)
                      and f >= (1.5 if d0 else 1.0) and not fails)
        # Webinar (Dec 2026): after costs, Sharpe turns negative above 20% turnover (ASI) - keep it low;
        # and drop alphas whose Sharpe falls 60%+ under investability constraints.
        to = row.get("turnover") or 0
        inv = row.get("inv_sharpe")
        tradable = inv is None or s <= 0 or inv >= 0.4 * s
        pp_ok = (c["region"] in PP_REGIONS and s >= PP_SHARPE and not pp_blocking(fails) and count_ops(c["code"]) <= PP_OPS
                 and len(c["fields"]) <= PP_FIELDS and 1 < to < (20 if c["region"] == "ASI" else 30) and tradable)
        reg_ok = reg_ok and tradable
        wanted = (reg_ok and self.target != "powerpool") or (pp_ok and self.target != "regular")
        if wanted and row["alpha_id"] in submitted_ids(self.brain):
            wanted = False                      # already submitted: nothing to do
        if wanted and row["alpha_id"] not in self.checked:
            self.checked.add(row["alpha_id"])
            entry = dict(c=c, row=row, kind="regular" if reg_ok else "powerpool", pp_ok=pp_ok)
            # BRAIN's own sub-universe test already passed: send straight to Check.
            self.queue_check(entry)
        elif s >= 1.0 and fails and not wanted:
            say(f"    near miss ({' '.join(fails)}): see the Learn notes on that test")

    def record_csv(self, c, row):
        new = not os.path.exists(CSV_FILE)
        with open(CSV_FILE, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "idea", "stage", "alpha_id", "sharpe", "fitness", "turnover", "fails",
                            "universe", "neutralization", "decay", "code"])
            w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M"), c["idea"], c["stage"], row.get("alpha_id"),
                        row.get("sharpe"), row.get("fitness"), row.get("turnover"),
                        " ".join(row.get("fails") or []) or row.get("error", ""), c["universe"], c["neut"],
                        c["decay"], c["code"]])

    def per_idea(self, name):
        return sum(1 for f in self.finalists if f[0] == name)

    def queue_check(self, entry):
        stored = self.check_done.get(entry["row"]["alpha_id"])
        stale = stored is not None and not any(x.get("result") in ("FAIL", "ERROR") for x in stored)
        if stored is not None and not stale:    # failed on an earlier run: still fails, reuse the answer
            self.handle_check(entry, stored)
        else:
            self.check_wait.append(entry)

    def submission_check(self, entry):
        checks = self.brain.check(entry["row"]["alpha_id"])
        return entry, checks

    def handle_check(self, entry, checks):
        c, row = entry["c"], entry["row"]
        if self.per_idea(c["idea"]) >= 3:
            return          # 3 finalists of one idea is plenty: the rest are near-copies
        if checks:
            self.check_done[row["alpha_id"]] = checks
            json.dump(self.check_done, open(CHECKS_FILE, "w"))
        fails = [x.get("name") for x in checks if x.get("result") in ("FAIL", "ERROR")]
        if "ALREADY_SUBMITTED" in fails:
            return
        if (entry.get("kind") == "regular" and entry.get("pp_ok") and fails
                and set(fails) <= {"PROD_CORRELATION", "SELF_CORRELATION"}):
            # Power Pool ignores correlation with alphas outside the Power Pool: submit it as Power Pool
            log(f"  CHECK {row['alpha_id']}: fails {' '.join(fails)} as a regular alpha - "
                "still fine as a POWER POOL alpha (that test doesn't apply to Power Pool)")
            entry = dict(entry, kind="powerpool")
        if entry.get("kind") == "powerpool":
            fails = pp_blocking(fails)
            for x in checks:     # a copy of a Power Pool alpha you already submitted
                v = x.get("value")
                if x.get("name") == "POWER_POOL_CORRELATION" and isinstance(v, (int, float)) and v > 0.5 \
                        and "POWER_POOL_CORRELATION" not in fails:
                    fails.append("POWER_POOL_CORRELATION")
        if fails:
            self.check_fails[c["idea"]] = self.check_fails.get(c["idea"], 0) + 1
        corr = "  ".join(f"{x.get('name')}={x.get('value')}" for x in checks
                         if "CORRELATION" in (x.get("name") or ""))
        if not checks:
            log(f"  CHECK {row['alpha_id']}: no answer from BRAIN - run Check Submission on the website")
            return
        if fails:
            log(f"  CHECK {row['alpha_id']} {c['idea']}: FAILS {' '.join(fails)}  ({corr})")
            return
        idea = self.ideas[c["idea"]]
        ops = count_ops(c["code"])
        pp = row["sharpe"] >= PP_SHARPE and ops <= PP_OPS and len(c["fields"]) <= PP_FIELDS
        desc = description(idea) + explain(c)
        fdesc = "; ".join(f"{f}: {idea['field_desc'][f]}" for f in c["fields"] if idea.get("field_desc", {}).get(f))
        if fdesc:
            desc = desc.replace("\nRationale for operators used:", f" Field used - {fdesc[:300]}\nRationale for operators used:")
        name = f"{c['idea']}_{row['alpha_id']}"
        try:
            self.brain.request("PATCH", f"{API}/alphas/{row['alpha_id']}",
                               json={"name": name, "tags": [c["idea"], idea["category"]],
                                     "regular": {"description": desc}})
            got = self.brain.request("GET", f"{API}/alphas/{row['alpha_id']}").json()
            saved = bool(((got.get("regular") or {}).get("description") or "").strip())
        except Exception:
            saved = False
        kind = ("REGULAR" + (" + POWER POOL" if pp else "")) if entry.get("kind") == "regular" else \
            "PURE POWER POOL (counts toward the Power Pool daily quota)"
        block = (f"=== {kind} | {c['idea']} ({idea['region']}-D{c['delay']}-{idea['category']}) ===\n"
                 f"{PLATFORM}/alpha/{row['alpha_id']}\n"
                 f"Sharpe {row['sharpe']}  investable Sharpe {row.get('inv_sharpe')}  fitness {row['fitness']}  "
                 f"turnover {row['turnover']}%  {corr}\n"
                 f"Settings: {idea['region']} | D{c['delay']} | {c['universe']} | {c['neut'].title()} | Decay {c['decay']} | "
                 f"Truncation 0.08 | Pasteurization On | NaN Off\n{c['code']}\n"
                 f"{ops} operators, {len(c['fields'])} fields"
                 f"{' | Power Pool eligible (tag it PowerPoolSelected)' if pp else ''}"
                 f"{' | likely ATOM (one dataset)' if (idea.get('dataset') and 'rank(cap)' not in c['code']) or idea['category'] == 'pv' else ''}\n"
                 f"Description: {'already saved on the alpha' if saved else 'NOT saved - paste it into Properties > Description'}:\n{desc}\n")
        pyramid = f"{idea['region']}-D{c.get('delay', 1)}-{idea['category']}"
        # Uniqueness drives the value factor (pay): fetch prod-correlation for the ranking.
        try:
            prod = self.brain.wait(f"{API}/alphas/{row['alpha_id']}/correlations/prod").json().get("max")
        except Exception:
            prod = None
        block += f"Prod-correlation (uniqueness; lower = higher value factor): {prod}\n"
        self.finalists.append((c["idea"], row["sharpe"], block, pyramid, prod,
                               dict(alpha_id=row["alpha_id"], region=c["region"], neut=c["neut"],
                                    universe=c["universe"], kind=entry.get("kind"), delay=c.get("delay", 1))))
        self.meta.setdefault(row["alpha_id"], {}).update(prod_corr=prod, kind=entry.get("kind"))
        with open(FINAL_FILE, "a") as f:
            f.write(block + "\n")
        log("\n*** FINALIST ***\n" + block)

    # ---------- main loop ----------
    def run(self):
        self.probes()
        log(f"{len(self.queue)} probes queued from {len(self.ideas)} ideas "
            f"(multi-simulation: {MULTI} x {BATCH}).")
        sims = ThreadPoolExecutor(MULTI)
        chk = ThreadPoolExecutor(2)
        running, checking = {}, {}
        try:
            while True:
                quota_ok = self.remaining is None or self.remaining > QUOTA_FLOOR
                while self.queue and len(running) < MULTI and self.sent < self.max_sims and quota_ok:
                    batch = self.take_batch()
                    if not batch:
                        break
                    self.sent += len(batch)
                    running[sims.submit(self.run_batch, batch)] = batch
                now = time.time()
                while self.check_times and now - self.check_times[0] > 3600:
                    self.check_times.popleft()
                # strongest first; drop ideas that already have 3 finalists (the rest are near-copies)
                self.check_wait = deque(sorted((e for e in self.check_wait if self.per_idea(e["c"]["idea"]) < 3
                                                and self.check_fails.get(e["c"]["idea"], 0) < 5),
                                               key=lambda e: -e["row"]["sharpe"]))
                while self.check_wait and len(checking) < 2 and len(self.check_times) < CHECKS_PER_HOUR:
                    self.check_times.append(now)
                    checking[chk.submit(self.submission_check, self.check_wait.popleft())] = 1
                if not running and not checking:
                    if self.check_wait:
                        log("  waiting for the hourly correlation-check allowance...")
                        time.sleep(120)
                        continue
                    break
                done, _ = wait(list(running) + list(checking), timeout=120, return_when=FIRST_COMPLETED)
                for fut in done:
                    if fut in checking:
                        checking.pop(fut)
                        try:
                            self.handle_check(*fut.result())
                        except Exception as e:
                            log(f"  CHECK ERROR {type(e).__name__}: {e}")
                        continue
                    batch = running.pop(fut)
                    try:
                        rows = fut.result()
                    except Exception as e:
                        rows = [dict(error=f"{type(e).__name__}: {e}")] * len(batch)
                    for c, row in zip(batch, rows):
                        if not row.get("error"):
                            self.cache[key(c)] = row
                        self.record_csv(c, row)
                        self.handle(c, row)
                    json.dump(self.cache, open(CACHE_FILE, "w"))
                    if self.remaining is not None:
                        log(f"  [{self.sent} sent this run | {self.remaining} simulations left today]")
        except KeyboardInterrupt:
            log("Stopped by Control+C.")
        json.dump(self.cache, open(CACHE_FILE, "w"))
        json.dump(self.meta, open(META_FILE, "w"))
        with open(RUNS_FILE, "a") as f:
            f.write(json.dumps(dict(time=datetime.now().isoformat(timespec="minutes"), ideas=sorted(self.ideas),
                                    sims=self.sent, new_results=self.n_new, errors=self.n_errors,
                                    fails=self.fail_counts, finalists=len(self.finalists),
                                    best={k: v[0] for k, v in self.best.items()})) + "\n")
        log("\n=== SUMMARY ===")
        for name in self.ideas:
            best = self.best.get(name)
            log(f"  {name:18} best Sharpe {best[0]:.2f} ({best[1]})" if best else f"  {name:18} no result")
        log(f"{len(self.finalists)} alphas passed every consultant test this run (see {FINAL_FILE}).")
        # Today's picks: best version of each idea, strongest first, one per pyramid before doubling up,
        # at most DAILY_QUOTA (BRAIN allows 4 alpha submissions a day). Sharpe under 1.2 only as a last resort.
        best = {}
        for f in sorted(self.finalists, key=lambda f: -f[1]):
            best.setdefault(f[0], f)
        # strong first, then unique (prod-corr under 0.7 beats crowded), then Sharpe
        ranked = sorted(best.values(), key=lambda f: (f[1] < 1.2, (f[4] if f[4] is not None else 0.7) >= 0.7, -f[1]))
        picks, seen = [], set()
        is_pp = lambda f: len(f) > 5 and f[5].get("kind") == "powerpool"
        room = lambda f: not is_pp(f) or sum(map(is_pp, picks)) < PP_DAILY
        for f in ranked:
            if f[3] not in seen and len(picks) < DAILY_QUOTA and room(f):
                picks.append(f)
                seen.add(f[3])
        for f in ranked:
            if f not in picks and len(picks) < DAILY_QUOTA and room(f):
                picks.append(f)
        if picks:
            log(f"\n=== SUBMIT THESE {len(picks)} (daily quota {DAILY_QUOTA}, at most {PP_DAILY} pure Power Pool; one per pyramid first; "
                "Sharpe under 1.2 marked WEAK) ===\n")
            for name, sharpe, block, pyramid, *_ in picks:
                log(f"[{pyramid}]{'  WEAK - submit only if nothing better' if sharpe < 1.2 else ''}\n{block}")
        if not self.finalists:
            log("None yet. Ideas with best Sharpe under 1.0 have no signal: replace them in ideas.py.\n"
                "Ideas at 1.2-1.5: refine the IDEA (better field, peer group, event timing), not the parameters.")
        log("Nothing was submitted. Open each finalist, click Check Submission, then submit.")


def explore_data(brain, region, dataset, delay=1, universe=None):
    """Read the Data page through the API: pick fields from their descriptions, not by guessing."""
    base = dict(region=region if not dataset else "USA", delay=1, universe="TOP3000", instrumentType="EQUITY")
    if dataset and ":" in dataset:                       # e.g. --fields EUR:option8
        base["region"], dataset = dataset.split(":", 1)
        base["universe"] = {"USA": "TOP3000", "EUR": "TOP2500", "ASI": "MINVOL1M", "GLB": "TOP3000"}.get(base["region"], "TOP3000")
    base["delay"] = delay
    if universe:
        base["universe"] = universe
    url = f"{API}/data-fields" if dataset else f"{API}/data-sets"
    params = dict(base, limit=50, offset=0, **({"dataset.id": dataset} if dataset else {}))
    rows = []
    while True:
        r = brain.request("GET", url, params=params)
        page = r.json().get("results", []) if r.ok else []
        rows += page
        if len(page) < 50:
            break
        params["offset"] += 50
    if not rows:
        print(f"Nothing returned ({r.status_code}): {r.text[:200]}")
        return
    if dataset:
        print(f"{len(rows)} fields in {dataset} ({base['region']} D{base['delay']} {base['universe']}). Fewer alphas = less crowded = lower prod-correlation.\n")
        for f in sorted(rows, key=lambda f: f.get("alphaCount") or 0):
            print(f"{f.get('id'):45} {f.get('type', ''):7} cov {f.get('coverage')}  alphas {f.get('alphaCount')}  "
                  f"users {f.get('userCount')}\n    {(f.get('description') or '')[:150]}")
    else:
        print(f"{len(rows)} datasets in {base['region']} D{base['delay']} {base['universe']} (sorted by fewest alphas):\n")
        for d in sorted(rows, key=lambda d: d.get("alphaCount") or 0):
            extra = {k: v for k, v in d.items() if "ultiplier" in k or "pyramid" in k.lower()}
            print(f"{d.get('id'):22} {(d.get('category') or {}).get('id', ''):14} alphas {d.get('alphaCount')}  "
                  f"value {d.get('valueScore')}  fields {d.get('fieldCount')}  {d.get('name')} {extra or ''}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ideas", help="comma-separated idea names to run (default: all)")
    ap.add_argument("--max-sims", type=int, default=400, help="simulations to send this run (default 400)")
    ap.add_argument("--dry", action="store_true", help="print the probes and exit, no login")
    ap.add_argument("--target", choices=["both", "regular", "powerpool"], default="both",
                    help="which alphas to look for (default both)")
    ap.add_argument("--datasets", metavar="REGION", help="list datasets (category, alphas, value score) and exit")
    ap.add_argument("--fields", metavar="DATASET", help="list a dataset's fields with descriptions and exit")
    ap.add_argument("--regions", action="store_true", help="list the regions and universes your account can simulate")
    ap.add_argument("--delay", type=int, default=1, help="with --datasets/--fields: delay 0 or 1")
    ap.add_argument("--universe", help="with --datasets/--fields: e.g. TOP600")
    args = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)
    wanted = args.ideas.split(",") if args.ideas else []
    chosen = [i for i in IDEAS if not wanted or any(i["name"] == w or (w.endswith("*") and i["name"].startswith(w[:-1]))
                                                     for w in wanted)]
    if args.dry:
        for idea in chosen:
            if idea.get("dataset"):
                print(f"\n{idea['name']} ({idea['region']}-D1-{idea['category']}): dataset {idea['dataset']} - "
                      f"fields are read from BRAIN at run time\n  template: {idea['exprs']}")
                continue
            print(f"\n{idea['name']} ({idea['region']}-D{idea.get('delay', 1)}-{idea['category']}): {idea['idea']}")
            for fi, ei in itertools.product(range(len(idea["fieldsets"])), range(len(idea["exprs"]))):
                c = make(idea, fi, ei, idea["windows"][0], idea["groups"][0], idea["neutral"][0], idea["decays"][0])
                print(f"  probe: {c['code']}   [{count_ops(c['code'])} ops, {len(c['fields'])} fields]")
            n = len(idea["windows"]) * len(idea["groups"]) * len(idea["neutral"]) * len(idea["decays"])
            print(f"  up to {min(n, MAX_VARIANTS)} variations per implementation if the probe shows a signal")
        return
    email, password = credentials()
    if args.regions:
        opts = region_options(Brain(email, password))
        for reg, unis in sorted(opts.items()):
            print(f"{reg:5} {', '.join(unis)}")
        if not opts:
            print("BRAIN did not return the list.")
        os._exit(0)
    if args.datasets or args.fields:
        explore_data(Brain(email, password), args.datasets or "USA", args.fields, args.delay, args.universe)
        os._exit(0)
    Engine(Brain(email, password), chosen, args.max_sims, args.target).run()
    os._exit(0)


if __name__ == "__main__":
    main()
