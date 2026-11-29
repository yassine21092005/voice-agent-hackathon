"""Forecast model, pure Python (no database): delivery calendar, HAR features, least squares, quantiles.

Shared by the live engine (`forecast.py`) and the reproducible backtest (`forecast_backtest.py`).
See `forecast.py` for the model's description.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date as Date, timedelta

WEEK, MONTH, YEAR, DOW_N = 6, 26, 312, 4
FEATURES = ("day", "week", "month", "dow", "season")
MAX_HORIZON = 14
MIN_TRAIN_ROWS = 60
CLOSED = {"12-25", "01-01", "05-01"}  # no delivery (zero-order days in the data)


# ───────── Calendar: Mon–Sat delivery days ─────────


def is_delivery_day(iso: str) -> bool:
    return Date.fromisoformat(iso).weekday() < 6


def is_closed(iso: str) -> bool:
    return iso[5:] in CLOSED


def delivery_days(start: str, end: str) -> list[str]:
    """Every Mon–Sat date from start to end inclusive (closed days included: they keep the 6-per-week rhythm)."""
    out, d, last = [], Date.fromisoformat(start), Date.fromisoformat(end)
    while d <= last:
        if d.weekday() < 6:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def next_delivery_day(iso: str) -> str:
    d = Date.fromisoformat(iso) + timedelta(days=1)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d.isoformat()


# ───────── Model: features, least squares, quantiles (pure functions, tested on synthetic series) ─────────


def prefix_sums(y: list[float]) -> list[float]:
    cs = [0.0]
    for v in y:
        cs.append(cs[-1] + v)
    return cs


def _mean(cs: list[float], a: int, b: int) -> float:
    """Mean of y[a..b] inclusive, clipped to the series start (0 when nothing is left)."""
    a = max(a, 0)
    return (cs[b + 1] - cs[a]) / (b - a + 1) if b >= a else 0.0


def features(y: list[float], cs: list[float], t: int, target: int) -> list[float]:
    """The 5 regressors to forecast y[target] from what is known at the origin t (t < target)."""
    day = y[t]
    week = _mean(cs, t - WEEK + 1, t)
    month = _mean(cs, t - MONTH + 1, t)
    same = [y[target - WEEK * k] for k in range(1, 2 * DOW_N + 3) if 0 <= target - WEEK * k <= t][:DOW_N]
    dow = sum(same) / len(same) if same else week
    ly = target - YEAR  # same delivery day last year
    ly_level = _mean(cs, t - YEAR - MONTH + 1, t - YEAR) if t - YEAR >= 0 else 0.0
    ly_around = _mean(cs, ly - WEEK + 1, ly) if ly >= 0 else 0.0
    season = month * ly_around / ly_level if ly_level > 0 else month
    return [day, week, month, dow, season]


def solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (a small, well-conditioned system). Singular → zeros."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            return [0.0] * n
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c] / m[c][c]
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    return [m[i][n] / m[i][i] for i in range(n)]


def least_squares(x: list[list[float]], y: list[float], ridge: float = 1e-6) -> list[float]:
    """Coefficients minimising Σ (y − x·w)², via the normal equations (XᵀX + εI) w = Xᵀy."""
    k = len(x[0])
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for row, target in zip(x, y):
        for i in range(k):
            ri = row[i]
            xty[i] += ri * target
            xi = xtx[i]
            for j in range(i, k):
                xi[j] += ri * row[j]
    for i in range(k):
        xtx[i][i] += ridge * (1 + xtx[i][i])
        for j in range(i):
            xtx[i][j] = xtx[j][i]
    return solve(xtx, xty)


def quantile(values: list[float], q: float) -> float:
    """Linear-interpolated quantile (q in [0, 1])."""
    if not values:
        return 0.0
    s = sorted(values)
    pos = q * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def dot(w: list[float], x: list[float]) -> float:
    return sum(a * b for a, b in zip(w, x))


@dataclass
class Model:
    coef: list[float]
    q10: float  # residual quantiles (actual − forecast)
    q90: float
    rows: int
    fallback: bool = False  # not enough history: month mean

    def predict(self, x: list[float]) -> float:
        return max(0.0, dot(self.coef, x))


FALLBACK_COEF = [0.0, 0.0, 1.0, 0.0, 0.0]  # = mean of the last 26 delivery days


def fit(y: list[float], h: int, first: int, last: int, cols: tuple[int, ...] = (0, 1, 2, 3, 4),
        skip: set[int] | None = None, cs: list[float] | None = None) -> Model:
    """Fit the horizon-h model on targets first..last (indexes in y). `cols` picks features (backtest variants),
    `skip` drops target days (closed days). The residual band uses the most recent year of targets."""
    cs = cs or prefix_sums(y)
    first = max(first, h)
    xs, ys = [], []
    for target in range(first, last + 1):
        if skip and target in skip:
            continue
        f = features(y, cs, target - h, target)
        xs.append([f[c] for c in cols])
        ys.append(y[target])
    if len(xs) < MIN_TRAIN_ROWS or not any(ys):
        coef = [FALLBACK_COEF[c] for c in cols] if 2 in cols else [1.0 / len(cols)] * len(cols)
        resid = [yy - max(0.0, dot(coef, xx)) for xx, yy in zip(xs, ys)]
        return Model(coef, quantile(resid, 0.1), quantile(resid, 0.9), len(xs), fallback=True)
    coef = least_squares(xs, ys)
    recent = list(zip(xs, ys))[-YEAR:]
    resid = [yy - max(0.0, dot(coef, xx)) for xx, yy in recent]
    return Model(coef, quantile(resid, 0.1), quantile(resid, 0.9), len(xs))


# ───────── Risk rule (shared by the live engine and the alert backtest: one definition of a level) ─────────

ARRIVAL_LOW = 0.5  # arrivals below half the usual 2-day volume = supply alert
NORMAL_WINDOW = 78  # 3 months of delivery days for "normal" arrivals
DISRUPTED = 0.7  # recent arrivals below 70 % of the usual for the demand = disrupted supply
# « Delivered almost every day »: received on at least 90 % of the open delivery days of the last 3 months. In the
# data, the 5 small-boat rock fish are at 97–99 %, the next product at 89 %: for the others, a day without arrivals is
# their normal rhythm, not a collapse (backtest: the collapse signal on every product is right 0.6 % of the time).
DAILY_SHARE = 0.9


def receipt_share(daily: list[float]) -> float:
    """Share of the open delivery days of a window with a supplier receipt."""
    return sum(1 for v in daily if v > 0) / len(daily) if daily else 0.0


def normal_arrivals(daily: list[float]) -> tuple[float, float]:
    """(mean daily arrivals, median of the 2-day arrivals (day before + day)) of a window of open days."""
    if not daily:
        return 0.0, 0.0
    pairs = [daily[k - 1] + daily[k] for k in range(1, len(daily))]
    return sum(daily) / len(daily), quantile(pairs, 0.5)


def supply_buffer(mean_daily_arrivals: float, mean_demand: float) -> float:
    """Usual over-buying (arrivals / demand, 1 to 1.5): the buyer covers the forecast with this margin."""
    return min(1.5, max(1.0, mean_daily_arrivals / mean_demand)) if mean_demand > 0 else 1.0


def recent_supply_ratio(recent_arrivals: float, needed: float, supplier_alert: bool) -> float:
    """Arrivals of the last 6 delivery days / what they usually are for that demand; 1 unless disrupted (< 70 %).
    A supplier shortage declared this week caps it at 0.5."""
    ratio = min(1.0, recent_arrivals / needed) if needed > 0 else 1.0
    if ratio >= DISRUPTED:
        ratio = 1.0
    return min(ratio, 0.5) if supplier_alert else ratio


def assumed_factor(ratio_recent: float, k_beyond: int) -> float:
    """Scale of the assumed arrivals on the k-th day past the known supplier orders (the gap closes by half a day)."""
    factor = 1 - (1 - ratio_recent) * 0.5 ** (k_beyond - 1)
    return 1.0 if factor >= 0.9 else factor


def risk_level(*, supply: float, demand: float, low: float, high: float, collapse: bool, alert: bool,
               assumed: bool, factor: float, has_history: bool) -> str:
    """high if supply < the band's low end, arrivals collapse or a supplier declared a shortage · medium if supply <
    the band's high end (an assumed normal supply raises no alert) · low otherwise."""
    if not has_history and demand == 0:
        return "low"
    if supply < low or collapse or alert:
        return "high"
    if supply < high and not (assumed and factor == 1):
        return "medium"
    return "low"
