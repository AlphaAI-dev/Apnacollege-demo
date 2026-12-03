"""
Your alpha ideas. The engine (brain_ideas.py) only tests VARIATIONS of what is written
here; it never invents ideas (consultant rule: "do not use automation as a source of
alpha ideas"). Every idea needs an economic reason you could explain in one minute.

How to add an idea: copy a block and fill in
  name      short id, used in alpha names and tags
  region    USA / EUR / ASI / GLB ...         category  dataset category (pyramid)
  idea      the economic story (goes into the Power Pool description)
  data      why these fields measure that story
  ops       why these operators
  fieldsets one dict per group of SIMILAR fields to try, e.g. [{"X": "f1"}, {"X": "f2"}]
  exprs     1-2 implementations; {X},{Y} = fields, {d} = window, {G} = group
  windows   simple values only (5, 20, 60, 120, 252)
  groups    group used inside group_rank etc.   neutral  settings neutralization
  decays    settings decay values               universe settings universe
Fields that turn out not to exist on your account are skipped automatically.
"""

IDEAS = [
    dict(
        name="pead_surprise", region="USA", category="sentiment",
        idea="Post-earnings-announcement drift: after a positive earnings surprise the price keeps "
             "drifting up for weeks because investors under-react to the news.",
        data="snt1_d1_earningssurprise measures how far reported earnings beat or missed the consensus.",
        ops="ts_backfill carries the last surprise between reports; ts_mean smooths it; group_rank compares "
            "each stock with its industry peers so the bet is not a sector bet.",
        fieldsets=[{"X": "snt1_d1_earningssurprise"}],
        exprs=["group_rank(ts_mean(ts_backfill({X}, 60), {d}), {G})",
               "group_rank(ts_backfill({X}, 60), {G})"],
        windows=[5, 20, 60], groups=["subindustry", "industry"],
        neutral=["SUBINDUSTRY", "INDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name="analyst_consensus", region="USA", category="sentiment",
        idea="Stocks with a strong buy consensus from many analysts outperform: the consensus reflects "
             "information that is priced in slowly.",
        data="snt1_d1_buyrecpercent is the share of analysts rating Buy; snt1_d1_analystcoverage filters out "
             "stocks followed by too few analysts, where the ratio is noise.",
        ops="ts_backfill fills gaps; group_rank compares within industry; the coverage condition keeps only "
            "stocks with at least 3 analysts.",
        fieldsets=[{"X": "snt1_d1_buyrecpercent", "Y": "snt1_d1_analystcoverage"}],
        exprs=["group_rank(ts_backfill({X}, 60), {G}) * (ts_backfill({Y}, 60) > 2)",
               "group_rank(ts_delta(ts_backfill({X}, 60), {d}), {G}) * (ts_backfill({Y}, 60) > 2)"],
        windows=[20, 60, 120], groups=["industry", "sector"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name="sentiment_trend", region="USA", category="sentiment",
        idea="Persistent positive news sentiment signals improving fundamentals that the market prices in "
             "gradually; one-day spikes are noise, so only the smoothed trend is used.",
        data="snt1_cored1_score is a daily sentiment score for each company (positive = bullish).",
        ops="ts_decay_linear smooths the fast daily score so turnover stays low; rank makes it cross-sectional.",
        fieldsets=[{"X": "snt1_cored1_score"}],
        exprs=["rank(ts_decay_linear(ts_backfill({X}, 20), {d}))",
               "group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})"],
        windows=[5, 20, 60], groups=["industry", "sector"],
        neutral=["INDUSTRY", "MARKET"], decays=[6, 8], universe="TOP3000",
    ),
    dict(
        name="cheap_implied_vol", region="USA", category="option",
        idea="When options price a stock's volatility below the volatility it actually shows, option traders "
             "expect calm; such stocks earn a premium over stocks with expensive implied volatility.",
        data="implied_volatility_call_120 is the option-implied volatility; parkinson_volatility_120 the "
             "realised high-low volatility over the same horizon.",
        ops="the ratio compares the two; ts_backfill fills short gaps; minus sign goes long cheap implied vol; "
            "group_rank keeps the bet within industry.",
        fieldsets=[{"X": "implied_volatility_call_120", "Y": "parkinson_volatility_120"},
                   {"X": "implied_volatility_call_60", "Y": "parkinson_volatility_60"}],
        exprs=["-group_rank(ts_backfill({X}, 5) / ts_backfill({Y}, 5), {G})",
               "-group_rank(ts_mean(ts_backfill({X}, 5) / ts_backfill({Y}, 5), {d}), {G})"],
        windows=[5, 20], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name="asset_efficiency", region="USA", category="fundamental",
        idea="Companies whose sales per dollar of assets is improving are getting more efficient; the market "
             "is slow to reward improving efficiency.",
        data="sales / assets is asset turnover, a standard efficiency ratio.",
        ops="ts_backfill fills between quarterly reports; ts_delta over a year measures the improvement; "
            "group_rank compares within industry because asset intensity differs by industry.",
        fieldsets=[{"X": "sales", "Y": "assets"}],
        exprs=["group_rank(ts_delta(ts_backfill({X}, 120) / ts_backfill({Y}, 120), {d}), {G})"],
        windows=[120, 252], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name="accrual_quality", region="USA", category="fundamental",
        idea="Earnings backed by cash are more persistent than earnings made of accruals; firms with cash flow "
             "above their reported income outperform (accrual anomaly).",
        data="cashflow_op minus operating_income is the cash part beyond accounting income, scaled by assets "
             "so firms of any size compare.",
        ops="ts_backfill fills between reports; division scales by size; group_rank compares within industry.",
        fieldsets=[{"X": "cashflow_op", "Y": "operating_income", "Z": "assets"}],
        exprs=["group_rank((ts_backfill({X}, 120) - ts_backfill({Y}, 120)) / ts_backfill({Z}, 120), {G})"],
        windows=[252], groups=["industry", "sector"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
]
