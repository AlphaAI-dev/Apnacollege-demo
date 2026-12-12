# Python Alpha: translation of the Fast Expression sweep template
#   group_rank(ts_rank(ts_backfill(FIELD, 60), 252), industry)
# Paste into BRAIN (Language: Python). Replace FIELD below with the field from the original alpha
# (MATRIX fields only). Settings: same region/universe/delay as the original, Lookback >= 320.
# Tag it with the original Fast Expression alpha ID.
from brain.alphas import alpha
import numpy as np
import numpy.typing as npt

FIELD = "FIELD_ID_HERE"
BACKFILL, WINDOW = 60, 252


def backfill_last(x, d):
    """Fast Expression ts_backfill(x, d) for every row: carry the last value forward up to d rows."""
    out = x.copy()
    last = np.full(x.shape[1], np.nan, dtype=np.float64)
    age = np.zeros(x.shape[1])
    for t in range(x.shape[0]):
        row = x[t]
        ok = ~np.isnan(row)
        last[ok], age[ok] = row[ok], 0
        age[~ok] += 1
        out[t] = np.where(ok, row, np.where(age <= d, last, np.nan))
    return out


def ts_rank_today(x, d):
    """Rank of today's value within the last d rows, 0..1 (Fast Expression ts_rank)."""
    w = x[-d:]
    today = w[-1]
    valid = np.sum(~np.isnan(w), axis=0)
    below = np.sum(w < today, axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = below / np.maximum(valid - 1, 1)
    r[np.isnan(today) | (valid < 2)] = np.nan
    return r


def group_rank(a, groups):
    """Rank within each group, 0..1 (Fast Expression group_rank)."""
    out = np.full_like(a, np.nan)
    for g in np.unique(groups[~np.isnan(groups)]):
        m = (groups == g) & ~np.isnan(a)
        n = m.sum()
        if n == 1:
            out[m] = 0.5
        elif n > 1:
            order = a[m].argsort().argsort()
            out[m] = order / (n - 1)
    return out


def neutralize_scale(a, u):
    a = a.copy()
    a[~u.astype(bool)] = np.nan              # pasteurize: only stocks in the universe today
    a = a - np.nanmean(a)                    # market neutral (settings neutralization adds industry)
    norm = np.nansum(np.abs(a))
    return a / norm if norm > 0 else a


@alpha(data=[FIELD, "industry"], store=[])
def group_ts_rank(data, store) -> npt.NDArray[np.float32]:
    x = backfill_last(np.asarray(getattr(data, FIELD), dtype=np.float64), BACKFILL)
    a = ts_rank_today(x, WINDOW)
    a = group_rank(a, np.asarray(data.industry[-1], dtype=np.float64))
    return neutralize_scale(a, data.universe[-1]).astype(np.float32)
