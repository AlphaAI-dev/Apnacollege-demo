"""
Grounded alpha research agent (the "AI in Alpha Research" webinar homework), adapted from
the Power Pool lab of Alpha Harness (MIT, github.com/residual-lab/alpha-harness).

  python3 llm_agent.py --region EUR --delay 0 --universe TOP2500 --dataset other553 \
      --hint "negative tone in financial text predicts weak returns"

What it does
  1. Reads the dataset's REAL fields and BRAIN's REAL operator list (grounding).
  2. Asks an LLM for alpha ideas: hypothesis + expression, as JSON (structured output).
  3. Validates each one offline: every operator and field must exist, at most 8 operators
     and 3 fields (Power Pool), at least one field from the dataset. Invalid ones are sent
     back to the LLM with the reason (up to 2 retries) - no simulation is wasted on them.
  4. Remembers earlier results (results/ideas_all.csv) and tells the LLM what worked.
  5. Saves the valid ideas to results/llm_ideas.json. ideas.py loads that file, so the
     normal engine (brain_ideas.py / daily.py) simulates them in multi-sim batches, runs
     Check Submission and writes the Power Pool description from the hypothesis.
  Add --run to simulate them straight away.

Model (default --model free costs nothing):
  free    Google Gemini free tier (AI Studio key, no card needed). Put this in ~/.llm_config
          (chmod 600; it is NOT in the repo):
            {"api_key": "YOUR_AI_STUDIO_KEY"}
          Optional: "model": "...", "base_url": "..." to use another free OpenAI-compatible
          service instead, e.g. OpenRouter's ":free" models (base_url https://openrouter.ai/api/v1).
  opus | sonnet | fable  Claude API (paid per token, NOT included in Claude Pro; needs
          `ant auth login` or ANTHROPIC_API_KEY and pip3 install anthropic). --effort medium|high.
Only field names, field descriptions, operator names and earlier Sharpe values are sent
to the model - never your BRAIN login.
"""
import argparse
import csv
import json
import os
import re
import stat
import sys

import requests

from brain_search import API, Brain, credentials
import brain_ideas as bi

CONFIG = os.path.expanduser("~/.llm_config")
OUT_FILE = f"{bi.RESULTS}/llm_ideas.json"
GROUPS = {"country", "industry", "subindustry", "currency", "market", "sector", "exchange"}
PRICE = ["close", "open", "high", "low", "vwap", "volume", "adv20", "returns", "cap"]
RETRIES = 2

SYSTEM = """\
You write Alphas for WorldQuant BRAIN in Fast Expression. Every one must be a Power Pool Alpha.

HOW BRAIN READS AN ALPHA
- One expression, evaluated each day for every stock. High value = long, low value = short.
- MATRIX field: one value per stock per day. VECTOR field: put it inside vec_avg(...) or another vec_ operator.
- Group fields (industry, subindustry, sector, market, country) only go in the group input of group_ operators.
- Fill gaps of sparse fields with ts_backfill(field, d). Lookbacks: 5 week, 20 month, 60 quarter, 120 half year, 252 year.
- Use ONLY the operators and fields listed in the message, spelled exactly. Never invent one: a made-up
  name wastes a simulation from a limited daily quota.

POWER POOL RULES
1. At most 8 operators: every call and every + - * / ^ < > ? counts; ts_backfill does not.
2. At most 3 different data fields (group fields not counted), at least 1 from the dataset in the message.
3. Turnover should stay low: prefer smoothing (ts_mean, ts_decay_linear) and slow windows (20-252 days).

WHAT TO WRITE
- Each alpha needs a real economic hypothesis (why it should predict returns), not a random formula.
- Vary the idea, not only the numbers: a level or its change; against its own history (ts_rank, ts_zscore,
  ts_delta); against peers (group_rank); one field against another (ratio, difference); smoothing.
- Earlier alphas on this dataset are listed with their Sharpe. Build on what worked, never repeat one.

ANSWER: only JSON:
{"plan": "one sentence: which fields you chose and why",
 "alphas": [{"hypothesis": "2-3 sentences: the economic reason", "expression": "...",
             "direction": "why long high / short low (or the reverse)"}]}
"""


# ---------- LLM ----------

CLAUDE = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "fable": "claude-fable-5-2"}
SCHEMA = {
    "type": "object",
    "properties": {
        "plan": {"type": "string"},
        "alphas": {"type": "array", "items": {
            "type": "object",
            "properties": {"hypothesis": {"type": "string"}, "expression": {"type": "string"},
                           "direction": {"type": "string"}},
            "required": ["hypothesis", "expression", "direction"], "additionalProperties": False}},
    },
    "required": ["plan", "alphas"], "additionalProperties": False,
}


def claude_chat(cfg, messages):
    """Claude via the Anthropic SDK: adaptive thinking, chosen effort, JSON-schema output."""
    import anthropic
    client = anthropic.Anthropic()          # ANTHROPIC_API_KEY or an `ant auth login` profile
    system = messages[0]["content"]
    convo = messages[1:]
    try:
        r = client.beta.messages.create(
            model=cfg["model"], max_tokens=16000, system=system, messages=convo,
            output_config={"effort": cfg["effort"], "format": {"type": "json_schema", "schema": SCHEMA}},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    except TypeError:
        sys.exit("Your anthropic package is too old for these models (Python 3.9 can only install old "
                 "versions). Install Python 3.12 (brew install python@3.12), then: "
                 "python3.12 -m pip install anthropic requests && python3.12 llm_agent.py ...")
    except anthropic.AuthenticationError:
        sys.exit("Claude login missing: run `ant auth login` (or export ANTHROPIC_API_KEY=...).")
    except anthropic.RateLimitError:
        sys.exit("Claude rate limit hit - wait a minute and rerun.")
    except anthropic.APIStatusError as e:
        sys.exit(f"Claude API error {e.status_code}: {str(e)[:300]}")
    except anthropic.APIConnectionError:
        sys.exit("Could not reach the Claude API (network).")
    if r.stop_reason == "refusal":
        print("Claude declined this request; try another --hint.")
        return {"alphas": []}
    u = r.usage
    print(f"  [{r.model} effort {cfg['effort']}: {u.input_tokens} in / {u.output_tokens} out tokens]")
    text = next((b.text for b in r.content if b.type == "text"), "{}")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"alphas": []}


GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai"


def llm_config(model="free", effort="medium"):
    if model in CLAUDE or model.startswith("claude-"):
        return {"provider": "claude", "model": CLAUDE.get(model, model), "effort": effort}
    cfg = {}
    if os.path.exists(CONFIG):
        if os.stat(CONFIG).st_mode & (stat.S_IRGRP | stat.S_IROTH):
            os.chmod(CONFIG, 0o600)
        cfg = json.load(open(CONFIG))
    cfg["provider"] = "openai_compat"
    cfg["model"] = cfg.get("model", "gemini-2.5-flash") if model == "free" else model
    cfg["base_url"] = os.environ.get("LLM_BASE_URL", cfg.get("base_url", GEMINI))
    cfg["api_key"] = os.environ.get("LLM_API_KEY", cfg.get("api_key", ""))
    if not cfg["api_key"]:
        sys.exit(f"No LLM key. Create {CONFIG} as shown at the top of llm_agent.py, then chmod 600 it.")
    return cfg


def chat(cfg, messages):
    if cfg["provider"] == "claude":
        return claude_chat(cfg, messages)
    url = f"{cfg['base_url'].rstrip('/')}/chat/completions"
    body = {"model": cfg["model"], "messages": messages, "temperature": 0.7,
            "response_format": {"type": "json_object"}}
    hdr = {"Authorization": f"Bearer {cfg['api_key']}"}
    r = requests.post(url, timeout=180, headers=hdr, json=body)
    if r.status_code == 400:                 # some free models reject response_format
        body.pop("response_format")
        r = requests.post(url, timeout=180, headers=hdr, json=body)
    if r.status_code == 429:
        sys.exit("Free-tier limit reached for now - wait a minute (or until tomorrow) and rerun.")
    if not r.ok:
        sys.exit(f"LLM error {r.status_code}: {r.text[:300]}")
    text = r.json()["choices"][0]["message"]["content"]
    m = re.search(r"\{.*\}", text, re.S)                # tolerate ```json fences
    try:
        return json.loads(m.group(0) if m else text)
    except json.JSONDecodeError:
        return {"alphas": []}


# ---------- BRAIN grounding ----------

def get_fields(brain, dataset, region, delay, universe):
    params = {"dataset.id": dataset, "region": region, "delay": delay, "universe": universe,
              "instrumentType": "EQUITY", "limit": 50, "offset": 0}
    rows = []
    while True:
        r = brain.request("GET", f"{API}/data-fields", params=params)
        page = r.json().get("results", []) if r.ok else []
        rows += page
        if len(page) < 50:
            return rows
        params["offset"] += 50


def get_operators(brain):
    r = brain.request("GET", f"{API}/operators")
    ops = r.json() if r.ok else []
    ops = ops.get("results", ops) if isinstance(ops, dict) else ops
    return {o["name"]: o for o in ops if isinstance(o, dict) and o.get("name")}


# ---------- offline validation ----------

def validate(expr, operators, fields, dataset_fields):
    """None if the expression is safe to simulate, else the reason (sent back to the LLM)."""
    if expr.count("(") != expr.count(")"):
        return "unbalanced parentheses"
    calls = set(re.findall(r"\b([a-z_][a-z0-9_]*)\s*\(", expr))
    bad = sorted(c for c in calls if c not in operators)
    if bad:
        return f"unknown operators {bad}"
    named = set(re.findall(r"\b([a-z_][a-z0-9_]*)\s*=(?!=)", expr))
    idents = set(re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\b", expr)) - calls - named - {"true", "false", "nan"}
    unknown = sorted(i for i in idents if i not in fields and i not in GROUPS)
    if unknown:
        return f"unknown fields {unknown}"
    used = {i for i in idents if i in fields}
    if len(used) > 3:
        return f"{len(used)} data fields (max 3)"
    if not used & dataset_fields:
        return "uses no field from the dataset"
    n = bi.count_ops(expr)
    if n > 8:
        return f"{n} operators (max 8)"
    for f in used:
        if fields[f].get("type") == "VECTOR" and not re.search(rf"vec_\w+\(\s*{f}\b", expr):
            return f"{f} is a VECTOR field: wrap it in vec_avg()"
    return None


# ---------- memory: what was tried before ----------

def history(dataset, n=15):
    if not os.path.exists(bi.CSV_FILE):
        return []
    rows = [r for r in csv.DictReader(open(bi.CSV_FILE)) if dataset in (r.get("code") or "")]
    best = {}
    for r in rows:
        try:
            s = float(r["sharpe"])
        except (TypeError, ValueError):
            continue
        if r["code"] not in best or s > best[r["code"]]:
            best[r["code"]] = s
    return sorted(best.items(), key=lambda kv: -abs(kv[1]))[:n]


# ---------- agent ----------

def research(brain, cfg, a):
    fields = {f["id"]: f for f in get_fields(brain, a.dataset, a.region, a.delay, a.universe)
              if f.get("type") in ("MATRIX", "VECTOR") and (f.get("coverage") or 0) >= a.min_coverage}
    if not fields:
        sys.exit(f"No usable fields in {a.dataset} for {a.region} D{a.delay} {a.universe} "
                 f"(coverage >= {a.min_coverage}).")
    dataset_fields = set(fields)
    menu = sorted(fields.values(), key=lambda f: (f.get("alphaCount") or 0))[:150]
    operators = get_operators(brain)
    all_fields = dict(fields)
    for p in PRICE:
        all_fields.setdefault(p, {"id": p, "type": "MATRIX"})
    field_lines = "\n".join(
        f"{f['id']} [{f.get('type')}, coverage {round(100 * (f.get('coverage') or 0))}%, "
        f"used by {f.get('alphaCount', 0)} alphas] {(f.get('description') or '')[:120]}" for f in menu)
    op_lines = ", ".join(sorted(operators))
    past = history(a.dataset)
    past_lines = "\n".join(f"Sharpe {s:+.2f}: {c}" for c, s in past) or "none yet"
    user = (f"Region {a.region}, delay {a.delay}, universe {a.universe}. Dataset {a.dataset}.\n"
            f"Research direction: {a.hint or 'your best economic idea for this data'}\n"
            f"Write {a.n} different alphas.\n\nFIELDS (fewest alphas first = least crowded, higher value):\n"
            f"{field_lines}\nPrice/volume fields also allowed: {', '.join(PRICE)}\n\n"
            f"OPERATORS: {op_lines}\n\nEARLIER ALPHAS ON THIS DATASET:\n{past_lines}")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    good, seen = [], {c for c, _ in past}
    for attempt in range(RETRIES + 1):
        out = chat(cfg, messages)
        if attempt == 0 and out.get("plan"):
            print(f"Plan: {out['plan']}")
        errors = []
        for x in out.get("alphas", []):
            expr = (x.get("expression") or "").strip()
            if not expr or expr in seen:
                continue
            seen.add(expr)
            why = validate(expr, operators, all_fields, dataset_fields)
            if why:
                errors.append(f"{expr}  ->  {why}")
            else:
                good.append(x)
                print(f"  OK   {expr}")
        for e in errors:
            print(f"  BAD  {e}")
        if not errors or len(good) >= a.n:
            break
        messages += [{"role": "assistant", "content": json.dumps(out)},
                     {"role": "user", "content": "These were rejected, fix them (same JSON format, only the "
                                                 "fixed alphas):\n" + "\n".join(errors)}]
    return good, all_fields


def to_ideas(good, all_fields, a):
    ideas = []
    for i, x in enumerate(good):
        expr = x["expression"].strip()
        used = sorted({t for t in re.findall(r"\b([a-zA-Z_]\w*)\b", expr) if t in all_fields})
        desc = "; ".join(f"{f}: {(all_fields[f].get('description') or 'price/volume data')[:90]}" for f in used)
        ideas.append(dict(
            name=f"llm_{a.dataset}_{i}", region=a.region, delay=a.delay, universe=a.universe,
            category=a.category, idea=x.get("hypothesis", "").strip(),
            data=f"{desc}. Direction: {x.get('direction', '').strip()}",
            ops="See steps below.",
            fieldsets=[{f"F{k}": f for k, f in enumerate(used)}],
            exprs=[expr.replace("{", "{{").replace("}", "}}")],
            windows=[0], groups=["industry"], neutral=a.neutral.split(","), decays=[int(d) for d in a.decays.split(",")],
            source="llm"))
    return ideas


def main():
    ap = argparse.ArgumentParser(description="Grounded LLM alpha research agent")
    ap.add_argument("--region", default="USA")
    ap.add_argument("--delay", type=int, default=1)
    ap.add_argument("--universe", default="TOP3000")
    ap.add_argument("--dataset", required=True, help="dataset id, e.g. other553 (see brain_ideas.py --datasets)")
    ap.add_argument("--category", default="other", help="dataset category = pyramid (sentiment, model, ...)")
    ap.add_argument("--hint", default="", help="your research direction in plain English")
    ap.add_argument("--n", type=int, default=10, help="alphas to ask for")
    ap.add_argument("--neutral", default="INDUSTRY,SUBINDUSTRY")
    ap.add_argument("--decays", default="4,8")
    ap.add_argument("--min-coverage", type=float, default=0.5, help="webinar tip: prefer >= 0.7")
    ap.add_argument("--model", default="free",
                    help="free (Gemini / your ~/.llm_config, no cost) | opus | sonnet | fable (paid Claude API)")
    ap.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh"])
    ap.add_argument("--run", action="store_true", help="simulate the valid ideas right away")
    ap.add_argument("--max-sims", type=int, default=120)
    a = ap.parse_args()
    cfg = llm_config(a.model, a.effort)
    email, password = credentials()
    brain = Brain(email, password)
    good, all_fields = research(brain, cfg, a)
    if not good:
        print("The LLM produced no valid alpha. Try another --hint or dataset.")
        os._exit(1)
    os.makedirs(bi.RESULTS, exist_ok=True)
    saved = json.load(open(OUT_FILE)) if os.path.exists(OUT_FILE) else []
    new = to_ideas(good, all_fields, a)
    names = {i["name"] for i in new}
    saved = [i for i in saved if i["name"] not in names] + new
    json.dump(saved, open(OUT_FILE, "w"), indent=1)
    print(f"\n{len(new)} valid ideas saved to {OUT_FILE} (daily.py and brain_ideas.py now include them).")
    if a.run:
        bi.Engine(brain, new, a.max_sims, "both").run()
    else:
        print(f"Simulate them now:  python3 brain_ideas.py --ideas {','.join(sorted(names))}")
    os._exit(0)


if __name__ == "__main__":
    main()
