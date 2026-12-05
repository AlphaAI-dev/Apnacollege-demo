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
        name="iv_premium", region="USA", category="option",
        idea="Stocks whose option-implied volatility is high relative to the volatility they actually realise "
             "earn higher future returns: the implied-minus-realised volatility spread prices a risk premium "
             "(Bali & Hovakimian 2009). First run: the opposite bet had Sharpe -1.26, confirming the direction.",
        data="implied_volatility_call_120 is the option market's volatility forecast; parkinson_volatility_120 / "
             "historical_volatility_120 measure the volatility the stock actually showed over the same horizon.",
        ops="ts_backfill fills short gaps in option data; the ratio or difference measures the spread; ts_mean "
            "smooths it; group_rank compares within peers so the bet is not on volatile sectors.",
        fieldsets=[{"X": "implied_volatility_call_120", "Y": "parkinson_volatility_120"},
                   {"X": "implied_volatility_call_120", "Y": "historical_volatility_120"},
                   {"X": "implied_volatility_mean_120", "Y": "parkinson_volatility_120"}],
        exprs=["group_rank(ts_backfill({X}, 5) / ts_backfill({Y}, 5), {G})",
               "group_rank(ts_mean(ts_backfill({X}, 5) - ts_backfill({Y}, 5), {d}), {G})"],
        windows=[20, 60], groups=["subindustry", "industry"],
        neutral=["SUBINDUSTRY", "INDUSTRY", "SLOW_AND_FAST"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name="iv_premium_liquid", region="USA", category="option",
        idea="Same volatility-premium idea on the liquid TOP1000, where option prices are most informative and "
             "the signal does not depend on small stocks (sub-universe robustness).",
        data="implied_volatility_call_120 vs parkinson_volatility_120 (implied vs realised volatility).",
        ops="ts_backfill fills gaps; ratio/difference measures the spread; ts_mean smooths; group_rank within peers.",
        fieldsets=[{"X": "implied_volatility_call_120", "Y": "parkinson_volatility_120"},
                   {"X": "implied_volatility_call_120", "Y": "historical_volatility_120"}],
        exprs=["group_rank(ts_backfill({X}, 5) / ts_backfill({Y}, 5), {G})",
               "group_rank(ts_mean(ts_backfill({X}, 5) - ts_backfill({Y}, 5), {d}), {G})"],
        windows=[20, 60], groups=["subindustry", "industry"],
        neutral=["SUBINDUSTRY", "INDUSTRY"], decays=[4, 8], universe="TOP1000",
    ),
    dict(
        name="call_put_spread", region="USA", category="option",
        idea="Informed traders who expect good news buy calls, pushing call implied volatility above put implied "
             "volatility; stocks with a high call-minus-put volatility spread outperform (Cremers & Weinbaum 2010).",
        data="implied_volatility_call_X and implied_volatility_put_X are the implied volatilities of calls and puts "
             "on the same stock and horizon; their difference reveals one-sided demand.",
        ops="ts_backfill fills gaps; the difference is the spread; ts_mean smooths daily noise; group_rank within peers.",
        fieldsets=[{"X": "implied_volatility_call_120", "Y": "implied_volatility_put_120"},
                   {"X": "implied_volatility_call_30", "Y": "implied_volatility_put_30"}],
        exprs=["group_rank(ts_backfill({X}, 5) - ts_backfill({Y}, 5), {G})",
               "group_rank(ts_mean(ts_backfill({X}, 5) - ts_backfill({Y}, 5), {d}), {G})"],
        windows=[5, 20], groups=["subindustry", "industry"],
        neutral=["SUBINDUSTRY", "INDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name="call_put_liquid", region="USA", category="option",
        idea="Call-minus-put implied volatility spread (Cremers & Weinbaum 2010) on liquid stocks: on TOP3000 it "
             "reached Sharpe 2.0-2.5 but the profit sat in small caps (sub-universe fail); in TOP1000/TOP500 the "
             "option market is deep and informed, so the signal should hold in large stocks.",
        data="implied_volatility_call_X and implied_volatility_put_X for the same stock and horizon; their "
             "difference reveals one-sided demand from informed option traders.",
        ops="ts_backfill fills gaps; the difference is the spread; ts_mean smooths daily noise and lowers "
            "turnover; group_rank compares within peers.",
        fieldsets=[{"X": "implied_volatility_call_120", "Y": "implied_volatility_put_120"},
                   {"X": "implied_volatility_call_30", "Y": "implied_volatility_put_30"}],
        exprs=["group_rank(ts_mean(ts_backfill({X}, 5) - ts_backfill({Y}, 5), {d}), {G})"],
        windows=[5, 20], groups=["subindustry", "industry"],
        neutral=["SUBINDUSTRY", "INDUSTRY"], decays=[4, 8], universe="TOP1000",
    ),
    dict(
        name="iv_innovation", region="USA", category="option",
        idea="A rise in call implied volatility signals buying pressure from optimistic informed traders and a rise "
             "in put implied volatility signals pessimism; stocks whose call IV rose more than put IV outperform "
             "(An, Ang, Bali & Cakici 2014).",
        data="changes in implied_volatility_call_120 and implied_volatility_put_120 over the window.",
        ops="ts_backfill fills gaps; ts_delta measures the change; the difference nets call against put demand; "
            "group_rank within peers.",
        fieldsets=[{"X": "implied_volatility_call_120", "Y": "implied_volatility_put_120"}],
        exprs=["group_rank(ts_delta(ts_backfill({X}, 5), {d}) - ts_delta(ts_backfill({Y}, 5), {d}), {G})"],
        windows=[20, 60], groups=["subindustry", "industry"],
        neutral=["SUBINDUSTRY", "INDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    # ---------- ASI (Power Pool thematic is ASI; Max Trade is switched on automatically) ----------
    dict(
        name="asi_reversal", region="ASI", category="pv",
        idea="Short-term reversal: in Asian markets, dominated by retail flows, stocks that fell most over the "
             "last days tend to bounce back as temporary selling pressure fades (Jegadeesh 1990).",
        data="returns is the daily stock return; its recent sum measures the short-term price move.",
        ops="ts_sum adds the recent returns; the minus sign bets on reversal; group_rank compares within "
            "industry so the bet is not on whole sectors moving; decay in settings slows trading.",
        fieldsets=[{"X": "returns"}],
        exprs=["-group_rank(ts_sum({X}, {d}), {G})"],
        windows=[5, 20], groups=["industry", "subindustry"],
        neutral=["COUNTRY", "INDUSTRY"], decays=[6, 10], universe="MINVOL1M",
    ),
    dict(
        name="asi_low_vol", region="ASI", category="pv",
        idea="Low-volatility anomaly: calm stocks earn better risk-adjusted returns than volatile ones because "
             "constrained investors overpay for lottery-like volatile stocks (Baker, Bradley & Wurgler 2011).",
        data="returns is the daily stock return; its standard deviation over months measures volatility.",
        ops="ts_std_dev measures volatility; the minus sign goes long the calm stocks; group_rank compares "
            "within industry.",
        fieldsets=[{"X": "returns"}],
        exprs=["-group_rank(ts_std_dev({X}, {d}), {G})"],
        windows=[60, 120, 252], groups=["industry", "sector"],
        neutral=["COUNTRY", "INDUSTRY"], decays=[4, 8], universe="MINVOL1M",
    ),
    dict(
        name="asi_volume_attention", region="ASI", category="pv",
        idea="High-volume return premium: an unusual rise in trading volume draws investor attention and buying, "
             "and the stock tends to outperform afterwards (Gervais, Kaniel & Mingelgrin 2001).",
        data="volume is shares traded per day; recent volume over its longer average measures unusual activity.",
        ops="ts_mean averages volume over two horizons; the ratio is the volume shock; group_rank within industry.",
        fieldsets=[{"X": "volume"}],
        exprs=["group_rank(ts_mean({X}, 5) / ts_mean({X}, {d}), {G})"],
        windows=[60, 120], groups=["industry", "subindustry"],
        neutral=["COUNTRY", "INDUSTRY"], decays=[6, 10], universe="MINVOL1M",
    ),
    # ---------- model data (the Power Pool tutorial points to these strong raw fields) ----------
    dict(
        name="model_improvement", region="USA", category="model",
        idea="Companies whose model-estimated growth or analyst sentiment has improved over recent months are "
             "re-rated upward by the market with a lag, because investors update slowly to gradual improvement.",
        data="mdl110_growth is a model score of the company's growth profile; mdl110_analyst_sentiment summarises "
             "analyst opinion. Both are pre-processed model outputs, so they need little cleaning.",
        ops="ts_delta measures the improvement over the window; rank / group_rank make it cross-sectional "
            "(group_rank keeps it within industry).",
        fieldsets=[{"X": "mdl110_growth"}, {"X": "mdl110_analyst_sentiment"}],
        exprs=["rank(ts_delta({X}, {d}))", "group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})"],
        windows=[60, 120, 252], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY", "SLOW_AND_FAST"], decays=[0, 4], universe="TOP3000",
    ),
    # ---------- GLB (fewer alphas than USA = easier prod-correlation; country-neutral) ----------
    dict(
        name="glb_value_rank", region="GLB", category="model",
        idea="Stocks that a valuation model ranks as cheap relative to their industry peers outperform as prices "
             "converge to fundamental value; comparing within exchange x industry removes country effects.",
        data="star_val_industry_rank is a model ranking of each stock's valuation within its industry.",
        ops="quantile spreads the ranks evenly; group_normalize compares within exchange x industry groups "
            "(group_cartesian_product builds them) so the bet is neither country nor industry.",
        fieldsets=[{"X": "star_val_industry_rank"}],
        exprs=["group_normalize(quantile({X}), {G})", "group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})"],
        windows=[20, 60], groups=["group_cartesian_product(exchange, industry)", "group_cartesian_product(country, industry)"],
        neutral=["INDUSTRY", "COUNTRY"], decays=[0, 4], universe="MINVOL1M",
    ),
    # ---------- EUR (industry-level neutralization works well in Europe) ----------
    dict(
        name="eur_low_vol", region="EUR", category="pv",
        idea="Low-volatility anomaly in Europe: calm stocks earn better risk-adjusted returns than volatile ones, "
             "because constrained investors overpay for volatile lottery-like stocks.",
        data="returns is the daily stock return; its standard deviation over months measures volatility.",
        ops="ts_std_dev measures volatility; the minus sign goes long calm stocks; group_rank within industry.",
        fieldsets=[{"X": "returns"}],
        exprs=["-group_rank(ts_std_dev({X}, {d}), {G})"],
        windows=[60, 120, 252], groups=["industry", "sector"],
        neutral=["INDUSTRY", "SLOW"], decays=[4, 8], universe="TOP2500",
    ),
    dict(
        name="eur_reversal", region="EUR", category="pv",
        idea="Short-term reversal in Europe: stocks that fell most over the last days bounce back as temporary "
             "liquidity-driven selling pressure fades.",
        data="returns is the daily stock return; its recent sum measures the short-term move.",
        ops="ts_sum adds recent returns; minus sign bets on reversal; group_rank within industry; settings decay "
            "slows trading.",
        fieldsets=[{"X": "returns"}],
        exprs=["-group_rank(ts_sum({X}, {d}), {G})"],
        windows=[5, 20], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "REVERSION_AND_MOMENTUM"], decays=[6, 10], universe="TOP2500",
    ),
]

# Tested and showed no signal (best Sharpe under 0.5 on 2026-12-03). Kept for the record;
# their results are cached, so moving one back into IDEAS costs no simulations.
RETIRED = [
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
