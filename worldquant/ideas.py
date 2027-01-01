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
        neutral=["MARKET", "SECTOR", "SLOW"], decays=[4, 8], universe="TOP3000",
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
        neutral=["MARKET", "SECTOR", "SLOW"], decays=[4, 8], universe="TOP1000",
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
        neutral=["MARKET", "SECTOR", "SLOW"], decays=[4, 8], universe="TOP3000",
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
    # ---------- GLB (fewer alphas than USA = easier prod-correlation; country-neutral) ----------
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
    # ---------- dataset ideas: fields read from BRAIN at run time (template per field) ----------
    dict(
        name='insider_analytics', region="USA", category='model', dataset='model244', max_fields=10,
        idea='Insiders know their company best: stocks where insiders are net buyers outperform, while routine insider selling carries little information (Lakonishok & Lee 2001; Cohen, Malloy & Pomorski 2012).',
        data='model244 (Insider Transaction Analytics) turns insider filings into per-stock scores of insider activity.',
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='risk_alleviated_mom', region="USA", category='model', dataset='model68', max_fields=10,
        idea='Momentum works, but crashes hurt it; momentum scores with the crash risk scaled out deliver steadier returns (Barroso & Santa-Clara 2015; Daniel & Moskowitz 2016).',
        data='model68 (Risk-Alleviated Momentum Scores) provides momentum signals already adjusted for crash risk.',
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='intangible_value', region="USA", category='model', dataset='model313', max_fields=10,
        idea='Accounting expenses R&D and brand spending instead of capitalising them, so intangible-rich firms look expensive on book value but are often undervalued (Eisfeldt & Papanikolaou 2013; Peters & Taylor 2017).',
        data="model313 (Intangible Asset Factors) estimates each firm's intangible capital and related value factors.",
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='board_connections', region="USA", category='model', dataset='board_network', max_fields=10,
        idea='Firms whose directors are well connected get better information and resources and outperform (Larcker, So & Wang 2013).',
        data="board_network (Board Member Network Analysis) measures how central a company's board is in director networks.",
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='sustainable_profit', region="USA", category='other', dataset='sustainable_profit', max_fields=10,
        idea='Profitability premium: firms with high and durable profitability earn higher returns than the market expects (Novy-Marx 2013; quality-minus-junk, Asness et al. 2019).',
        data='sustainable_profit (Sustainable Profitability Factor Library) holds profitability and persistence measures.',
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='earnings_event_risk', region="USA", category='other', dataset='earnings_risk', max_fields=10,
        idea='Risk around earnings announcements is priced: investors demand a premium for holding stocks with high announcement risk and misprice how that risk resolves (Savor & Wilson 2016).',
        data="earnings_risk (Earnings Event Risk Model) estimates each stock's risk around its earnings events.",
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='forum_sentiment', region="USA", category='other', dataset='forum_sentiment', max_fields=10,
        idea='Retail investor forum sentiment moves prices: extreme optimism attracts buying that later reverses, and persistent sentiment trends carry information (Antweiler & Frank 2004; Chen et al. 2014).',
        data='forum_sentiment (Global Stock Forum Sentiment Signals) scores the tone of posts about each stock.',
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='transferred_sentiment', region="USA", category='sentiment', dataset='news_sentiment_transfer', max_fields=10,
        idea='News sentiment is priced slowly: stocks with improving news tone keep drifting up for days (Tetlock 2007; Tetlock, Saar-Tsechansky & Macskassy 2008).',
        data='news_sentiment_transfer (Transferred News Sentiment Analytics) scores the sentiment of news for each stock.',
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    dict(
        name='earnings_quality_est', region="USA", category='analyst', dataset='analyst55', max_fields=10,
        idea='Earnings that analysts expect to be of high quality (cash-backed, persistent) are more durable, and the market under-prices that quality (Sloan 1996 accrual anomaly).',
        data='analyst55 (Earning Quality Analyst Estimates) gives analyst forecasts of earnings-quality metrics.',
        ops='ts_backfill carries the last known value forward so sparse data covers every day; ts_mean smooths daily noise (first version) and ts_delta measures how the value changed (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "subindustry"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe="TOP3000",
    ),
    # ---------- ASI Power Pool theme: datasets recommended in the Dec-2026 webinar (turnover < 20%) ----------
    dict(
        name='asi_news_shift', region="ASI", category='other', dataset='ai_news_scores', max_fields=8,
        idea='A shift in news sentiment relative to its own long-run level signals new information that ASI investors price in gradually (WQ Dec-2026 webinar: 20-day change vs 1-year level).',
        data='ai_news_scores: AI-scored sentiment of news about each company.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), 20) - ts_mean(ts_backfill({X}, 20), 252), {G})', 'group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    dict(
        name='asi_nlp_sentiment', region="ASI", category='other', dataset='mmp_nlp_sentiment', max_fields=8,
        idea='Multilingual news tone captures local-language news that global investors read late; improving tone predicts drift (Tetlock 2007), especially in Asian markets.',
        data='mmp_nlp_sentiment: multilingual NLP sentiment signals for each stock.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), 20) - ts_mean(ts_backfill({X}, 20), 252), {G})', 'group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    dict(
        name='asi_news85', region="ASI", category='news', dataset='news85', max_fields=8,
        idea='News sentiment from a deep network: a sentiment change versus its long-run average marks news the market has not fully absorbed (WQ Dec-2026 webinar idea).',
        data='news85: DNN-based news sentiment analysis per stock.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), 20) - ts_mean(ts_backfill({X}, 20), 252), {G})', 'group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    dict(
        name='asi_page_views', region="ASI", category='sentiment', dataset='sentiment7', max_fields=8,
        idea='Unusual web page-view activity versus the previous 60 days measures a jump in investor attention, which precedes buying pressure (Da, Engelberg & Gao 2011; WQ Dec-2026 webinar idea).',
        data='sentiment7: webpage view statistics for each company.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), 5) / ts_mean(ts_backfill({X}, 20), 60), {G})', 'group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    dict(
        name='asi_insider_buying', region="ASI", category='model', dataset='model207', max_fields=8,
        idea='Net insider buying, scaled by market capitalization so large and small firms compare, predicts returns because insiders know their firm best (Lakonishok & Lee 2001; WQ Dec-2026 webinar idea).',
        data='model207: insider transaction model; cap is market capitalization used for scaling.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 60), {d}) / cap, {G})', 'group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    dict(
        name='asi_behavioral', region="ASI", category='model', dataset='behavioral_signals', max_fields=8,
        idea='Behavioural biases (overreaction, anchoring, attention) create predictable mispricing; behavioural factor scores capture it (recommended for ASI in the Dec-2026 webinar).',
        data='behavioral_signals: behavioural finance signal factors per stock.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    dict(
        name='asi_sales_alloc', region="ASI", category='model', dataset='model307', max_fields=8,
        idea="A firm's geographic sales mix links it to regional demand; changes in that exposure are priced slowly (recommended for ASI in the Dec-2026 webinar).",
        data='model307: global sales allocation model data per company.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    dict(
        name='asi_price_dl', region="ASI", category='model', dataset='price_signal_dl', max_fields=8,
        idea='Deep-learning price signals summarise price patterns into a forecast; smoothed, they give a slow, tradable signal (recommended for ASI in the Dec-2026 webinar).',
        data='price_signal_dl: deep learning price signal dataset.',
        ops='ts_backfill fills gaps; ts_mean smooths and compares a recent window with a long one; group_rank compares each stock with its peers; settings decay slows trading so turnover stays under 20% (after-cost Sharpe).',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe="MINVOL1M",
    ),
    # ---------- UNUSED FIELDS (3X multiplier, least crowded) - China Alpha Competition first ----------
    dict(
        name='unused_chn', region='CHN', category="auto", dataset="AUTO", unused_only=True,
        n_datasets=20, max_fields=4, max_alphas=2000, delay=1,
        idea='Unused data fields carry information no other alpha has priced yet: the webinar (Dec 2026) showed single-dataset alphas on unused fields have self-correlation 0.11 vs 0.49, higher out-of-sample Sharpe and a 3X multiplier. Each field is tested as its smoothed level and its change, ranked within peers.',
        data="Fields with zero existing alphas, chosen from the least-crowded, highest value-score datasets.",
        ops='ts_backfill fills gaps in sparse data; ts_mean smooths the level (first version) and ts_delta measures its change (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 60), {d}), {G})', 'group_rank(ts_rank(ts_backfill({X}, 60), 250), {G})'],
        windows=[60, 120], groups=["industry", "sector"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[10, 15], universe='TOP2000U',
    ),
    dict(
        name='unused_usa', region='USA', category="auto", dataset="AUTO", unused_only=True,
        n_datasets=8, max_fields=3, max_alphas=500, delay=1,
        idea='Unused data fields carry information no other alpha has priced yet: the webinar (Dec 2026) showed single-dataset alphas on unused fields have self-correlation 0.11 vs 0.49, higher out-of-sample Sharpe and a 3X multiplier. Each field is tested as its smoothed level and its change, ranked within peers.',
        data="Fields with zero existing alphas, chosen from the least-crowded, highest value-score datasets.",
        ops='ts_backfill fills gaps in sparse data; ts_mean smooths the level (first version) and ts_delta measures its change (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8], universe='TOP3000',
    ),
    dict(
        name='unused_asi', region='ASI', category="auto", dataset="AUTO", unused_only=True,
        n_datasets=8, max_fields=3, max_alphas=1000, delay=1,
        idea='Unused data fields carry information no other alpha has priced yet: the webinar (Dec 2026) showed single-dataset alphas on unused fields have self-correlation 0.11 vs 0.49, higher out-of-sample Sharpe and a 3X multiplier. Each field is tested as its smoothed level and its change, ranked within peers.',
        data="Fields with zero existing alphas, chosen from the least-crowded, highest value-score datasets.",
        ops='ts_backfill fills gaps in sparse data; ts_mean smooths the level (first version) and ts_delta measures its change (second version); group_rank compares each stock with its industry peers.',
        fieldsets=[], exprs=['group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})', 'group_rank(ts_delta(ts_backfill({X}, 20), {d}), {G})'],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["CROWDING", "REVERSION_AND_MOMENTUM"], decays=[8, 12], universe='MINVOL1M',
    ),
    dict(
        name="chn_funda", region="CHN", category="fundamental", dataset="china_funda_data", max_fields=12,
        idea="China A-shares are retail-driven: stocks that look fundamentally 'hot' get bid up and then mean-revert, "
             "while unloved fundamentals recover. Our first run found china_funda_data fields work in reverse "
             "(Sharpe 1.6, turnover 2.5%), consistent with retail over-extrapolation (Barberis, Shleifer & Vishny 1998).",
        data="china_funda_data: fundamental data for Chinese companies; fields are tested one at a time.",
        ops="ts_backfill fills gaps between reports; ts_mean smooths the level and ts_delta measures the change; "
            "ts_rank compares today's value with its own 1-year history; group_rank compares within peers. Low "
            "turnover keeps China's high trading costs small (the competition scores after-cost Sharpe).",
        fieldsets=[], exprs=["group_rank(ts_mean(ts_backfill({X}, 60), {d}), {G})",
                             "group_rank(ts_rank(ts_backfill({X}, 60), 250), {G})",
                             "group_rank(ts_delta(ts_backfill({X}, 60), {d}), {G})"],
        windows=[20, 60, 120], groups=["subindustry", "sector"],
        neutral=["SUBINDUSTRY", "SECTOR", "INDUSTRY"], decays=[10, 15], universe="TOP2000U",
    ),
    dict(
        name="eur_d0_blame_tone", region="EUR", delay=0, category="sentiment",
        idea="Companies whose financial texts use more blame-related language (excuses, attributing problems to "
             "others) tend to be hiding weak fundamentals; their stocks underperform peers as the problems "
             "surface (tone literature: Tetlock 2007, Loughran & McDonald 2011). Delay 0 trades the same day.",
        data="Financial Opinion Mining (other553): blame-term count scaled by total word count gives the share of "
             "blame language, so long documents are not penalised; underutilized fields earn a higher value factor.",
        ops="ts_backfill carries the last text forward; the ratio is the blame share; ts_mean smooths it; the minus "
            "sign shorts high-blame firms; group_rank compares within peers.",
        fieldsets=[{"X": "oth553_p_blamecnt", "Y": "oth553_p_wordcnt"},
                   {"X": "oth553_a_blamecnt", "Y": "oth553_a_wordcnt"},
                   {"X": "oth553_p_poscnt", "Y": "oth553_p_wordcnt"}],
        exprs=["group_rank(-ts_mean(ts_backfill({X}, 60) / ts_backfill({Y}, 60), {d}), {G})"],
        windows=[20, 60], groups=["industry", "sector"],
        neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[6, 10], universe="TOP2500",
    ),
    # Fast D1 (USA): overnight news/options/social data arrive before today's open. The change between the
    # _fast_d1 field and its regular D1 twin is the overnight information shock (docs: lower prod-correlation).
    *[dict(
        name=f"fastd1_{ds}", region="USA", category=cat, dataset=ds, fast_d1=True, max_fields=8,
        idea=f"Overnight information shock ({ds}): news, option activity and social chatter that arrive between "
             "yesterday's close and today's open move prices at the open; the jump from the regular D1 value to "
             "the Fast D1 value measures that new information before most investors trade on it.",
        data=f"{ds}: each _fast_d1 field is the same measure as its D1 twin but updated at today's open; their "
             "difference isolates what changed overnight.",
        ops="ts_backfill fills gaps; the difference is the overnight change; ts_mean over a few days smooths noise; "
            "group_rank compares peers so the bet is stock-specific.",
        fieldsets=[],
        exprs=["group_rank(ts_mean(ts_backfill({X}, 5) - ts_backfill({Y}, 5), {d}), {G})"],
        windows=[3, 10], groups=["subindustry", "industry"],
        neutral=neut, decays=[2, 4], universe="TOP3000",
    ) for ds, cat, neut in [("news21", "news", ["SUBINDUSTRY"]),
                            ("news46", "news", ["SUBINDUSTRY"]),
                            ("option24", "option", ["MARKET", "SECTOR"]),
                            ("socialmedia12", "socialmedia", ["INDUSTRY", "SUBINDUSTRY"]),
                            ("earningscall_sentiment", "other", ["INDUSTRY", "SUBINDUSTRY"])]],
    # China datasets recommended by BRAIN Learn (CHN region page); slow templates because China costs are high.
    *[dict(
        name=f"chn_{ds}", region="CHN", category=cat, dataset=ds, max_fields=6,
        idea=f"China A-shares, {ds} ({cat}): slow-moving fundamental, analyst and model information is absorbed "
             "gradually by a retail-heavy market; ranking stocks on its smoothed level and on its position "
             "versus the past year earns a premium after China's high trading costs.",
        data=f"{ds} is one of the datasets BRAIN recommends for CHN TOP2000U research.",
        ops="ts_backfill carries sparse reports forward; ts_mean / ts_rank over long windows keep turnover low; "
            "group_rank compares peers.",
        fieldsets=[],
        exprs=["group_rank(ts_mean(ts_backfill({X}, 60), {d}), {G})",
               "group_rank(ts_rank(ts_backfill({X}, 60), 250), {G})"],
        windows=[60, 120], groups=["industry", "sector"],
        neutral=["SUBINDUSTRY", "INDUSTRY", "SLOW"], decays=[10, 15], universe="TOP2000U",
    ) for ds, cat in [("model26", "model"), ("model53", "model"), ("model14", "model"), ("model25", "model"),
                      ("model31", "model"), ("model122", "model"), ("fundamental5", "fundamental"),
                      ("fundamental17", "fundamental"), ("fundamental27", "fundamental"),
                      ("analyst14", "analyst"), ("analyst17", "analyst")]],
    # AMR Delay 0 (TOP600): almost no alphas yet (pv1 has 718 vs 2.4M in USA D1) and pyramid multiplier 1.9
    # for news/sentiment/other - a new, uncrowded pyramid. News arrives during the day and D0 trades it same day.
    *[dict(
        name=f"amr_d0_{ds}", region="AMR", delay=0, category=cat, dataset=ds, max_fields=8, min_coverage=0.5,
        idea=f"Same-day news reaction ({ds}): positive news and sentiment are only partly priced on the day they "
             "arrive, so stocks with improving news scores keep outperforming peers over the next days "
             "(Tetlock 2007; Chan 2003). Delay 0 trades the information the same day.",
        data=f"{ds} ({cat}) scores company news and text; in AMR D0 it is almost unused, so the signal is "
             "unlikely to be correlated with existing production alphas.",
        ops="ts_backfill carries the last score over days with no news; ts_mean over a few days smooths noise; "
            "group_rank compares peers so the bet is stock-specific, not a sector bet.",
        fieldsets=[],
        exprs=["group_rank(ts_mean(ts_backfill({X}, 20), {d}), {G})",
               "group_rank(ts_backfill({X}, 20) - ts_mean(ts_backfill({X}, 20), 60), {G})"],
        windows=[3, 10], groups=["subindustry", "industry"],
        neutral=["SUBINDUSTRY", "INDUSTRY"], decays=[2, 4], universe="TOP600",
    ) for ds, cat in [("finnews_nlp_scores", "other"), ("ai_news_scores", "other"),
                      ("news_sentiment_nlp", "other"), ("event_sentiment_signals", "other"),
                      ("other296", "other"), ("news46", "news"), ("news73", "news"),
                      ("sentiment23", "sentiment"), ("analyst9", "analyst")]],
    # Classic documented anomalies on price/volume/shares/dividend data (pv1 exists in every region).
    *[dict(
        name=f"classic_{reg.lower()}_{key}", region=reg, category="pv", idea=idea, data=data, ops=ops,
        fieldsets=[fs], exprs=[expr], windows=[0], groups=["industry"],
        neutral=["INDUSTRY"], decays=[4, 8], universe=uni,
    ) for reg, uni in [("USA", "TOP3000"), ("EUR", "TOP2500")]
      for key, fs, expr, idea, data, ops in [
        ("issuance", {"A": "sharesout"}, "group_rank(-ts_delta(log({A}), 252), {G})",
         "Firms that issue new shares underperform and firms that buy back shares outperform (Pontiff & Woodgate 2008).",
         "sharesout is shares outstanding; its one-year log change is net share issuance.",
         "ts_delta measures the one-year change; the minus sign buys firms that shrink their share count; group_rank compares within industry."),
        ("div_yield", {"A": "dividend", "B": "close"}, "group_rank(ts_sum({A}, 252) / {B}, {G})",
         "High dividend-yield stocks earn a value premium over low-yield peers (Fama & French).",
         "dividend paid over the last year divided by the price is the dividend yield.",
         "ts_sum totals a year of dividends; dividing by close gives the yield; group_rank compares peers."),
        ("high52", {"A": "close", "B": "high"}, "group_rank({A} / ts_max({B}, 252), {G})",
         "Stocks near their 52-week high keep rising because investors anchor on the high and under-react (George & Hwang 2004).",
         "close and the 52-week high show how near the price is to its yearly peak.",
         "ts_max finds the yearly high; the ratio measures nearness to it; group_rank compares peers."),
        ("max_lottery", {"A": "returns"}, "group_rank(-ts_max({A}, 21), {G})",
         "Lottery-like stocks with extreme recent daily gains are overpriced and underperform (Bali, Cakici & Whitelaw 2011).",
         "daily returns over the past month.",
         "ts_max finds the largest daily gain; the minus sign shorts lottery stocks; group_rank compares peers."),
        ("mom_12_1", {"A": "close"}, "group_rank(ts_delay({A}, 21) / ts_delay({A}, 252), {G})",
         "Twelve-month momentum skipping the last month: past winners keep winning (Jegadeesh & Titman 1993).",
         "close price one month ago and one year ago give the 11-month return.",
         "ts_delay skips the short-term reversal month; the ratio is the 11-month return; group_rank compares peers."),
        ("amihud", {"A": "returns", "B": "volume", "C": "vwap"}, "group_rank(ts_mean(abs({A}) / ({B} * {C}), 20), {G})",
         "Illiquid stocks earn a premium for the risk of holding them (Amihud 2002).",
         "returns, volume and vwap give the price move per dollar traded.",
         "abs takes the size of the move; dividing by dollar volume scales it; ts_mean smooths a month; group_rank compares peers."),
        ("overnight", {"A": "open", "B": "close"}, "group_rank(ts_mean({A} / ts_delay({B}, 1) - 1, 20), {G})",
         "Overnight returns persist because different investor groups trade at the open (Lou, Polk & Skouras 2019).",
         "open versus the previous close is the overnight return.",
         "ts_delay gets yesterday's close; ts_mean averages a month of overnight returns; group_rank compares peers."),
    ]],
    # Research follow-ups to the one classic idea that showed signal (EUR share issuance, Sharpe 1.08).
    *[dict(
        name=f"research_{reg.lower()}_{key}", region=reg, category="pv", idea=idea, data=data, ops=ops,
        fieldsets=[fs], exprs=[expr], windows=[0], groups=["industry", "subindustry"],
        neutral=["INDUSTRY"], decays=[4, 8], universe=uni,
    ) for reg, uni in [("EUR", "TOP2500"), ("USA", "TOP3000")]
      for key, fs, expr, idea, data, ops in [
        ("issuance_3y", {"A": "sharesout"}, "group_rank(-ts_delta(log({A}), 756), {G})",
         "Composite share issuance: firms that kept issuing shares over three years underperform and firms that "
         "kept buying back outperform, because managers issue when shares are overvalued (Daniel & Titman 2006).",
         "sharesout is shares outstanding; its three-year log change is cumulative net issuance.",
         "ts_delta measures the three-year change; the minus sign buys firms shrinking their share count; "
         "group_rank compares within industry so it is not a sector bet."),
        ("vol_scaled_mom", {"A": "returns"}, "group_rank(ts_sum(ts_delay({A}, 21), 231) / ts_std_dev({A}, 252), {G})",
         "Risk-managed momentum: past 11-month winners keep winning, and scaling by volatility removes the crash "
         "risk that makes plain momentum unstable (Barroso & Santa-Clara 2015; Blitz, Huij & Martens 2011).",
         "daily returns give the 11-month return (skipping the last month) and the one-year volatility.",
         "ts_delay skips the reversal month; ts_sum adds 11 months of returns; dividing by ts_std_dev scales by "
         "risk; group_rank compares peers."),
    ]],
    # ===== DAILY SUBMISSION ENGINE: proven datasets x simple single-field templates =====
    # BRAIN tutorial method ("repeatedly change data fields with simple operators like rank / ts_rank").
    # Single dataset = ATOM, <=8 ops and 1 field = Power Pool eligible; one dataset per category = pyramids.
    *[dict(
        name=f"sweep_usa_{ds}", region="USA", category=cat, dataset=ds, max_fields=25, min_coverage=0.7,
        idea=f"{cat.capitalize()} signal from {ds}: stocks whose value of this measure is high compared with "
             "their own past and with industry peers are being re-rated by the market; the relative position "
             "predicts returns over the following weeks.",
        data=f"{ds} ({cat}); fields with at least 70% coverage of TOP3000 so the bet is broad.",
        ops="ts_backfill fills reporting gaps; ts_rank / ts_zscore / ts_delta compare the value with its own "
            "history; group_rank compares stocks within their group so the bet is not a sector bet.",
        fieldsets=[],
        exprs=["group_rank(ts_rank(ts_backfill({X}, 60), {d}), {G})",
               "group_rank(ts_zscore(ts_backfill({X}, 60), {d}), {G})",
               "group_rank(ts_delta(ts_backfill({X}, 60), {d}), {G})"],
        windows=[252, 126], groups=["industry", "sector"],
        neutral=neut, decays=[4, 8], universe="TOP3000",
    ) for ds, cat, neut in [
        ("analyst4", "analyst", ["INDUSTRY", "SLOW"]),
        ("fundamental6", "fundamental", ["INDUSTRY", "SLOW"]),
        ("model16", "model", ["INDUSTRY", "SUBINDUSTRY"]),
        ("news12", "news", ["SUBINDUSTRY", "INDUSTRY"]),
        ("option8", "option", ["MARKET", "SECTOR"]),
        ("socialmedia12", "socialmedia", ["INDUSTRY", "SUBINDUSTRY"]),
        ("sentiment1", "sentiment", ["INDUSTRY", "SUBINDUSTRY"]),
        ("insiders3", "insiders", ["INDUSTRY", "SUBINDUSTRY"]),
        ("shortinterest2", "shortinterest", ["INDUSTRY"]),
        ("earnings4", "earnings", ["INDUSTRY"]),
        ("model26", "model", ["INDUSTRY", "SUBINDUSTRY"]),
        ("fundamental2", "fundamental", ["INDUSTRY", "SLOW"])]],
    # EUR and GLB: the most-used dataset of each category (proven signal), same simple templates.
    *[dict(
        name=f"sweep_{reg.lower()}", region=reg, category="auto", dataset="AUTO", popular=True,
        categories=["analyst", "fundamental", "model", "option", "news", "sentiment", "earnings",
                    "shortinterest", "insiders"],
        max_alphas=10**9, n_datasets=8, max_fields=12, min_coverage=0.6, keep_neutral=keep,
        idea="Cross-sectional signal: stocks whose value of this measure is high versus their own history and "
             "their peers are being re-rated; the relative position predicts returns over the next weeks.",
        data="The most-used dataset of each category in this region (signal known to exist).",
        ops="ts_backfill fills gaps; ts_rank / ts_zscore compare with own history; group_rank compares peers.",
        fieldsets=[],
        exprs=["group_rank(ts_rank(ts_backfill({X}, 60), {d}), {G})",
               "group_rank(ts_zscore(ts_backfill({X}, 60), {d}), {G})"],
        windows=[252, 126], groups=grp, neutral=neut, decays=[4, 8], universe=uni,
    ) for reg, uni, grp, neut, keep in [
        ("EUR", "TOP2500", ["industry", "sector"], ["INDUSTRY", "COUNTRY"], False),
        ("GLB", "TOP3000", ["country", "industry"], ["COUNTRY", "INDUSTRY"], True),
        # ASI theme x2: Crowding / RAM neutralization (Max Trade is switched on automatically for ASI)
        ("ASI", "MINVOL1M", ["industry", "sector"], ["CROWDING", "REVERSION_AND_MOMENTUM"], True)]],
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


# ===== Batch-run additions (Dec 31): more regions, ATOM-style single-dataset alphas =====
# Price/volume research ideas that showed signal in EUR (share issuance, risk-managed momentum),
# repeated in every region. One dataset (pv1) each, so they are ATOM-eligible.
_PV_RESEARCH = [
    ("issuance_1y", {"A": "sharesout"}, "group_rank(-log({A} / ts_delay({A}, 252)), {G})",
     "Firms that issue new shares underperform and firms that buy back shares outperform (Pontiff & Woodgate 2008).",
     "sharesout is shares outstanding; its one-year log change is net share issuance.",
     "ts_delay gives the share count a year ago; the log of the ratio is the one-year percent change (unitless); "
     "the minus sign buys firms that shrink their share count; group_rank compares within the group."),
    ("issuance_3y", {"A": "sharesout"}, "group_rank(-log({A} / ts_delay({A}, 756)), {G})",
     "Composite share issuance: firms that kept issuing shares over three years underperform and firms that kept "
     "buying back outperform, because managers issue when shares are overvalued (Daniel & Titman 2006).",
     "sharesout is shares outstanding; its three-year log change is cumulative net issuance.",
     "ts_delay gives the share count three years ago; the log of the ratio is the three-year percent change "
     "(unitless); the minus sign buys firms shrinking their share count; group_rank compares within the group."),
    ("vol_mom", {"A": "returns"}, "group_rank(ts_sum(ts_delay({A}, 21), 231) / ts_std_dev({A}, 252), {G})",
     "Risk-managed momentum: past 11-month winners keep winning, and scaling by volatility removes the crash risk "
     "that makes plain momentum unstable (Barroso & Santa-Clara 2015).",
     "daily returns give the 11-month return (skipping the last month) and the one-year volatility.",
     "ts_delay skips the reversal month; ts_sum adds 11 months; dividing by ts_std_dev scales by risk; "
     "group_rank compares peers."),
]


def _pv_ideas(reg, uni, neut, decays, groups=("industry", "sector")):
    return [dict(name=f"pv_{reg.lower()}_{key}", region=reg, category="pv", idea=idea, data=data, ops=ops,
                 fieldsets=[fs], exprs=[expr], windows=[0], groups=list(groups), neutral=neut, decays=decays,
                 universe=uni)
            for key, fs, expr, idea, data, ops in _PV_RESEARCH]


_SWEEP_TEXT = dict(
    idea="Cross-sectional signal: stocks whose value of this measure is high versus their own history and their "
         "peers are being re-rated; the relative position predicts returns over the next weeks.",
    data="The most-used dataset of each category in this region (signal known to exist).",
    ops="ts_backfill fills gaps; ts_rank / ts_zscore compare with own history; group_rank compares peers.",
)
_CATS = ["analyst", "fundamental", "model", "news", "sentiment", "earnings", "shortinterest", "insiders",
         "option", "institutions"]
_CHN_COVERED = ["model26", "model53", "model14", "model25", "model31", "model122", "fundamental5",
                "fundamental17", "fundamental27", "analyst14", "analyst17", "china_funda_data"]

IDEAS += [
    # New regions (universe read from your account; a region you can't use is skipped with a message).
    # Single-country markets: Market / Industry neutralization. Regular alphas (Power Pool is USA/EUR/ASI/GLB).
    *[dict(name=f"sweep_{reg.lower()}", region=reg, category="auto", dataset="AUTO", popular=True,
           categories=_CATS, max_alphas=10**9, n_datasets=8, max_fields=10, min_coverage=0.6, **_SWEEP_TEXT,
           fieldsets=[], exprs=["group_rank(ts_rank(ts_backfill({X}, 60), {d}), {G})",
                                "group_rank(ts_zscore(ts_backfill({X}, 60), {d}), {G})"],
           windows=[252, 126], groups=["industry", "sector"], neutral=["INDUSTRY", "MARKET"], decays=[4, 8],
           universe="AUTO")
      for reg in ["JPN", "IND", "KOR", "TWN", "HKG", "GBR", "DEU", "AMR"]],
    *[i for reg in ["JPN", "IND", "KOR", "TWN", "HKG", "GBR", "DEU", "AMR"]
      for i in _pv_ideas(reg, "AUTO", ["INDUSTRY", "MARKET"], [4, 8])],
    # ASI / GLB / CHN: the same price-volume research ideas
    *_pv_ideas("ASI", "MINVOL1M", ["INDUSTRY", "COUNTRY"], [4, 8]),
    *_pv_ideas("GLB", "TOP3000", ["COUNTRY", "INDUSTRY"], [4, 8], groups=("industry", "country")),
    *_pv_ideas("CHN", "TOP2000U", ["INDUSTRY", "SLOW"], [10, 15]),
    # model110 (global machine-learning stock model): mdl110_score gave Sharpe 2.8 in ASI with Statistical
    # neutralization (npqXYEJz). Same dataset in every other region - its sub-scores too (value, quality, ...).
    *[dict(name=f"m110_{reg.lower()}", region=reg, category="model", dataset="model110", max_fields=8,
           min_coverage=0.5,
           idea="A global machine-learning stock-selection model combines sentiment, quality, value, growth, "
                "momentum and alternative-data factors into one score; stocks whose score is high versus its own "
                "past year and versus industry peers outperform as the market catches up with that information.",
           data="model110 is a daily global stock-selection model; each field is its overall score or one of its "
                "factor sub-scores.",
           ops="ts_backfill fills gaps; ts_rank / ts_zscore compare today's score with its past year; group_rank "
               "compares within industry so the bet is not a sector bet.",
           fieldsets=[], exprs=["group_rank(ts_rank(ts_backfill({X}, 60), {d}), {G})",
                                "group_rank(ts_zscore(ts_backfill({X}, 60), {d}), {G})"],
           windows=[252], groups=["industry", "sector"], neutral=neut, decays=[4, 8], universe=uni)
      for reg, uni, neut in [("GLB", "TOP3000", ["STATISTICAL", "COUNTRY"]),
                             ("EUR", "TOP2500", ["STATISTICAL", "INDUSTRY"]),
                             ("USA", "TOP3000", ["STATISTICAL", "INDUSTRY"]),
                             ("ASI", "MINVOL1M", ["STATISTICAL", "SLOW_AND_FAST"]),
                             ("JPN", "AUTO", ["INDUSTRY", "MARKET"]), ("IND", "AUTO", ["INDUSTRY", "MARKET"]),
                             ("GBR", "AUTO", ["INDUSTRY", "MARKET"]), ("DEU", "AUTO", ["INDUSTRY", "MARKET"]),
                             ("KOR", "AUTO", ["INDUSTRY", "MARKET"]), ("TWN", "AUTO", ["INDUSTRY", "MARKET"]),
                             ("HKG", "AUTO", ["INDUSTRY", "MARKET"])]],
    # ASI: used-but-not-crowded datasets ranked by value score (higher pay, lower prod-corr)
    dict(name="sweep_asi_mid", region="ASI", category="auto", dataset="AUTO", min_alphas=50, max_alphas=20000,
         categories=_CATS, n_datasets=8, max_fields=8, min_coverage=0.6, **_SWEEP_TEXT,
         fieldsets=[], exprs=["group_rank(ts_rank(ts_backfill({X}, 60), {d}), {G})"],
         windows=[252, 126], groups=["industry", "sector"], neutral=["INDUSTRY", "COUNTRY"], decays=[4, 8],
         universe="MINVOL1M"),
    # USA: every sweep_usa_* dataset is already simulated (cached) - fresh proven datasets for AQP / Power Pool
    dict(name="sweep_usa_more", region="USA", category="auto", dataset="AUTO", popular=True, categories=_CATS,
         exclude=["analyst4", "fundamental6", "model16", "news12", "option8", "socialmedia12", "sentiment1",
                  "insiders3", "shortinterest2", "earnings4", "model26", "fundamental2", "news21", "news46",
                  "option24", "earningscall_sentiment", "model244", "model68", "model313", "board_network",
                  "sustainable_profit", "earnings_risk", "forum_sentiment", "news_sentiment_transfer", "analyst55"],
         max_alphas=10**9, n_datasets=12, max_fields=10, min_coverage=0.7, keep_neutral=False, **_SWEEP_TEXT,
         fieldsets=[], exprs=["group_rank(ts_rank(ts_backfill({X}, 60), {d}), {G})",
                              "group_rank(ts_zscore(ts_backfill({X}, 60), {d}), {G})"],
         windows=[252, 126], groups=["industry", "sector"], neutral=["INDUSTRY", "SUBINDUSTRY"], decays=[4, 8],
         universe="TOP3000"),
    # China (CAC 2026): proven datasets not covered by the chn_* ideas; slow templates for China's costs
    dict(name="sweep_chn", region="CHN", category="auto", dataset="AUTO", popular=True, categories=_CATS,
         exclude=_CHN_COVERED, max_alphas=10**9, n_datasets=10, max_fields=8, min_coverage=0.6, keep_neutral=True,
         **_SWEEP_TEXT, fieldsets=[],
         exprs=["group_rank(ts_rank(ts_backfill({X}, 60), {d}), {G})",
                "group_rank(ts_mean(ts_backfill({X}, 60), {d}), {G})"],
         windows=[252, 120], groups=["industry", "sector"], neutral=["SUBINDUSTRY", "INDUSTRY", "SLOW"],
         decays=[10, 15], universe="TOP2000U"),
]


# Ideas written by the grounded LLM agent (llm_agent.py), each with its own hypothesis.
# Review results/llm_ideas.json before relying on them; delete an entry to drop it.
import json as _json
import os as _os

_LLM_FILE = _os.path.join("results", "llm_ideas.json")
if _os.path.exists(_LLM_FILE):
    try:
        IDEAS += _json.load(open(_LLM_FILE))
    except ValueError:
        pass


# Paused: weeks of runs, no signal (best Sharpe < 1) or blocked (Japan test). Kept for reference.
_PAUSED = {"unused_chn", "unused_usa", "unused_asi", "asi_news_shift", "asi_nlp_sentiment", "asi_news85",
           "asi_page_views", "asi_insider_buying", "asi_behavioral", "asi_sales_alloc", "asi_price_dl",
           "pead_surprise", "analyst_consensus", "sentiment_trend", "asset_efficiency", "accrual_quality",
           "eur_low_vol", "asi_low_vol", "asi_reversal", "iv_innovation", "iv_premium_liquid"}
IDEAS = [i for i in IDEAS if i["name"] not in _PAUSED]
