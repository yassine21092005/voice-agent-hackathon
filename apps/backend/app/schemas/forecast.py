"""Forecast response models from the original ERP views."""
from typing import Literal

from pydantic import Field

from app.schemas.base import Schema
from app.schemas.domain import Id, IsoDate, Unit


RiskLevel = Literal["low", "medium", "high"]


class NextArrival(Schema):
    date: IsoDate
    qty: float
    purchase_order: str | None = None  # ACH-… number when a supplier order exists
    supply_assumed: bool | None = None  # no supplier order yet: assumed (the buyer covers the forecast as usual)


class PendingOrder(Schema):
    """A draft supplier order awaiting confirmation: NOT counted in the supply."""

    date: IsoDate
    qty: float
    purchase_order: str


class IncomingBefore(Schema):
    """Sent supplier orders (not drafts) still to receive by the delivery day."""

    qty: float
    date: IsoDate  # expected date of the first one


ShortageSignal = Literal["stock_out", "supplier", "collapse"]


class ForecastDay(Schema):
    """One delivery day: forecast demand (max of the model and what is already ordered) and its 10–90 % band."""

    date: IsoDate
    horizon: int  # delivery days after the last known day (today)
    forecast: float
    model: float | None = None  # the model's raw value (before taking the orders already placed into account)
    low: float
    high: float
    ordered: float  # quantity already ordered for that day
    closed: bool | None = None  # no delivery that day (25/12, 1/1, 1/5)


class ForecastRiskDay(ForecastDay):
    """A forecast day + the projected supply and the risk level."""

    supply: float  # stock in date on that day (FEFO projection) + arrivals expected up to that day
    arrivals: float  # arrivals expected that day
    supply_assumed: bool  # no supplier order known yet for that day: the buyer is assumed to cover the forecast
    pending_qty: float | None = None  # draft supplier orders due by that day (not counted in the supply)
    coverage: float  # supply − forecast (units; < 0 = shortfall)
    coverage_days: float | None = None  # supply / forecast
    arrivals_two_days: float | None = None  # arrivals the day before + that day
    arrivals_normal: float | None = None  # their 3-month median
    arrival_ratio: float | None = None
    level: RiskLevel
    reason: str
    has_history: bool | None = None
    signals: list[ShortageSignal] = []  # known shortages that day (see ShortageRisk.signals)


class ShortageRisk(Schema):
    product_id: Id
    product_name: str
    unit: Unit
    category: str
    date: IsoDate
    level: RiskLevel
    level_label: Literal["faible", "moyen", "élevé"]
    forecast: float
    low: float
    high: float
    ordered: float
    supply: float
    coverage: float
    coverage_days: float | None = None
    arrivals_two_days: float | None = None
    arrivals_normal: float | None = None
    arrival_ratio: float | None = None
    supply_assumed: bool  # that day's supply rests on the "buyer covers the forecast" assumption
    reason: str  # one French sentence
    next_arrival: NextArrival | None = None  # first sent supplier order, else the first assumed arrival
    pending_orders: list[PendingOrder]  # draft supplier orders (awaiting confirmation, not counted)
    # Sent supplier orders due by that day. NOT counted by the order review (stock in date only): a short line stays short.
    incoming_before_date: IncomingBefore | None = None
    # KNOWN shortages, facts rather than the forecast: stock_out (nothing left tonight for a new order, next delivery
    # day only) · supplier (shortage declared by the supplier, still open) · collapse (arrivals collapsed, products
    # delivered almost every day). The voice agent tells a client about a shortage only when this is not empty.
    signals: list[ShortageSignal] = []
    known_shortage: bool = False


class OutlookDay(Schema):
    date: IsoDate
    level: RiskLevel
    coverage_days: float | None = None
    forecast: float
    low: float
    high: float
    supply: float
    supply_assumed: bool
    reason: str
    signals: list[ShortageSignal] = []


class ShortageOutlookItem(ShortageRisk):
    worst_level: RiskLevel  # worst level over the horizon
    worst_date: IsoDate
    worst_reason: str
    days: list[OutlookDay]


class ShortageOutlook(Schema):
    today: IsoDate
    date: IsoDate
    horizon: int
    days: list[IsoDate]
    items: list[ShortageOutlookItem]  # riskiest first


class ForecastHistoryDay(Schema):
    date: IsoDate
    demand: float
    available: float  # stock available that morning (lots in date, after the previous days' movements)
    arrivals: float
    shortage: bool  # a delivered line was prepared at less than 50 % of the order


class ForecastSeasonality(Schema):
    by_month: list[float]  # 12 values, mean demand per delivery day (Jan → Dec)
    by_weekday: list[float]  # 6 values (Mon → Sat)


class ForecastModelInfo(Schema):
    features: list[str]
    coefficients: list[float]  # next-day model
    training_days: int
    fallback: bool  # not enough history: mean of the last 26 delivery days
    residual_low: float
    residual_high: float


class ForecastProductRef(Schema):
    id: Id
    name: str
    unit: Unit
    category: str


class ProductForecast(Schema):
    today: IsoDate
    product: ForecastProductRef
    risk: ShortageRisk
    days: list[ForecastRiskDay]
    history: list[ForecastHistoryDay]  # last 90 delivery days
    shortage_days: int  # over the whole history
    seasonality: ForecastSeasonality
    model: ForecastModelInfo


class BacktestError(Schema):
    horizon: int
    wmape: float  # %


class BacktestMethod(Schema):
    method: str
    label: str
    errors: list[BacktestError]


class BacktestHorizon(Schema):
    horizon: int
    label: str


class BacktestBest(Schema):
    method: str
    horizon: int
    wmape: float


class BacktestWeekTotal(Schema):
    model: float
    last_week: float


class BacktestProduct(Schema):
    id: Id
    name: str


class BacktestShortage(Schema):
    product_id: Id
    product_name: str
    shortage_days: int
    shortage_lines_pct: float
    demand_ratio_shortage: float | None = None  # demand / next-day forecast on shortage days
    demand_ratio_normal: float | None = None
    arrivals_shortage: float | None = None  # mean arrivals (day before + day) on shortage days
    arrivals_normal: float | None = None
    arrivals_normal_median: float | None = None


class BacktestAlertLevel(Schema):
    level: str  # high | medium | low
    days: int  # product × delivery days given this level the day before
    hits: int  # of which followed by a real shortage


class BacktestAlertTrigger(Schema):
    trigger: str  # collapse | supplier | supply
    label: str
    alerts: int  # "high" alerts with this trigger (one alert can have several)
    hits: int


class BacktestAlertSignal(Schema):
    """One signal on its own, replayed the day before (stock_out, supplier, collapse_daily, collapse_all, forecast, known)."""
    signal: str
    label: str
    alerts: int  # product × days where it fires
    hits: int  # of which followed by a shortage
    precision: float | None = None  # %
    recall: float | None = None  # % of the shortages
    false_per_week: float | None = None
    alerts_ordered: int  # the same, only on days the product was ordered (what a client could hear)
    precision_ordered: float | None = None
    false_per_week_ordered: float | None = None


class BacktestShortageCause(Schema):
    cause: str  # enough | partial | other
    label: str
    shortages: int
    announced: int  # announced the day before (high or medium)


class BacktestAlertProduct(Schema):
    product_id: Id
    product_name: str
    category: str
    shortages: int
    high: int
    high_hits: int
    medium: int
    medium_hits: int


class BacktestAlerts(Schema):
    """Levels the live engine would have given the day before, replayed on the test period, vs real shortages."""
    from_: IsoDate = Field(alias="from")
    to: IsoDate
    product_days: int
    shortages: int
    weeks: float
    base_rate: float | None = None  # % of product × days with a shortage
    levels: list[BacktestAlertLevel]
    precision_high: float | None = None  # % of "high" followed by a shortage
    precision_medium: float | None = None
    recall: float | None = None  # % of shortages announced high or medium
    recall_high: float | None = None
    false_high_per_week: float | None = None
    false_medium_per_week: float | None = None
    triggers: list[BacktestAlertTrigger]
    signals: list[BacktestAlertSignal] = []
    ordered_days: int | None = None  # product × days with at least one order
    base_rate_ordered: float | None = None  # % of them with a shortage
    causes: list[BacktestShortageCause]
    products: list[BacktestAlertProduct]  # products with a shortage or a "high" alert


class ForecastBacktest(Schema):
    today: IsoDate
    train_end: IsoDate
    test_start: IsoDate
    test_end: IsoDate
    products: list[BacktestProduct]
    horizons: list[BacktestHorizon]
    methods: list[BacktestMethod]
    best: BacktestBest
    week_total: BacktestWeekTotal  # WMAPE of the next-6-delivery-days total
    interval_coverage: float | None = None  # % of next-day test days inside the 10–90 % band
    shortages: list[BacktestShortage]  # rock fish
    alerts: BacktestAlerts | None = None  # the risk levels replayed the day before, vs real shortages
