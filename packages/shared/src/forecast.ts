/**
 * Demand forecast & shortage risk (apps/backend/app/services/forecast.py, schemas in app/schemas/views.py).
 *
 *  GET /api/forecast/shortages?date=&horizon=        → ShortageOutlook (every active product, riskiest first)
 *  GET /api/forecast/products/:id?date=&horizon=     → ProductForecast (history 90 d, forecast + risk per day, seasonality)
 *  GET /api/forecast/products/:id/risk?date=         → ShortageRisk (one product, one delivery day)
 *  GET /api/forecast/backtest                        → ForecastBacktest (methods × horizons, rock-fish shortage analysis)
 *
 * Vocabulary (UI and voice): « disponible » = stock + confirmed supplier arrivals (`supply`);
 * « demandé » = forecast demand (`forecast`, band `low`–`high`); « arrivage » = a supplier delivery.
 */
import type { Id, IsoDate, Unit } from "./domain";

export type RiskLevel = "low" | "medium" | "high";

export interface NextArrival {
  date: IsoDate;
  qty: number;
  purchaseOrder?: string;
  /** No supplier order yet: assumed (the buyer covers the forecast as usual). */
  supplyAssumed?: boolean;
}

/** Draft supplier order awaiting confirmation: NOT counted in `supply`. */
export interface PendingOrder { date: IsoDate; qty: number; purchaseOrder: string }

/** Sent supplier orders still to receive by the delivery day (the order review does not count them). */
export interface IncomingBefore { qty: number; date: IsoDate }

export interface ForecastDay {
  date: IsoDate;
  /** Delivery days after the last known day (today). */
  horizon: number;
  /** Forecast demand = max(model, already ordered). */
  forecast: number;
  model?: number;
  low: number;
  high: number;
  ordered: number;
  closed?: boolean;
}

export interface ForecastRiskDay extends ForecastDay {
  supply: number;
  arrivals: number;
  supplyAssumed: boolean;
  pendingQty?: number;
  coverage: number;
  coverageDays?: number;
  arrivalsTwoDays?: number;
  arrivalsNormal?: number;
  arrivalRatio?: number;
  level: RiskLevel;
  reason: string;
  hasHistory?: boolean;
  signals: ShortageSignal[];
}

export interface ShortageRisk {
  productId: Id;
  productName: string;
  unit: Unit;
  category: string;
  date: IsoDate;
  level: RiskLevel;
  levelLabel: "faible" | "moyen" | "élevé";
  forecast: number;
  low: number;
  high: number;
  ordered: number;
  supply: number;
  coverage: number;
  coverageDays?: number;
  arrivalsTwoDays?: number;
  arrivalsNormal?: number;
  arrivalRatio?: number;
  supplyAssumed: boolean;
  /** One French sentence. */
  reason: string;
  nextArrival?: NextArrival;
  pendingOrders: PendingOrder[];
  incomingBeforeDate?: IncomingBefore;
  /** KNOWN shortages (facts, not the forecast): the only ones the voice agent tells a client about. */
  signals: ShortageSignal[];
  knownShortage: boolean;
}

/** stock_out: nothing left tonight for a new order (next delivery day) · supplier: shortage declared by the supplier ·
 *  collapse: arrivals collapsed, for products delivered almost every day. */
export type ShortageSignal = "stock_out" | "supplier" | "collapse";

export interface OutlookDay {
  date: IsoDate;
  level: RiskLevel;
  coverageDays?: number;
  forecast: number;
  low: number;
  high: number;
  supply: number;
  supplyAssumed: boolean;
  reason: string;
  signals: ShortageSignal[];
}

export interface ShortageOutlookItem extends ShortageRisk {
  worstLevel: RiskLevel;
  worstDate: IsoDate;
  worstReason: string;
  days: OutlookDay[];
}

export interface ShortageOutlook {
  today: IsoDate;
  date: IsoDate;
  horizon: number;
  days: IsoDate[];
  /** Riskiest first. */
  items: ShortageOutlookItem[];
}

export interface ForecastHistoryDay {
  date: IsoDate;
  demand: number;
  /** Stock available that morning: lots received and in date, after the previous days' movements. */
  available: number;
  arrivals: number;
  /** A delivered line was prepared at less than 50 % of the order. */
  shortage: boolean;
}

export interface ProductForecast {
  today: IsoDate;
  product: { id: Id; name: string; unit: Unit; category: string };
  risk: ShortageRisk;
  days: ForecastRiskDay[];
  /** Last 90 delivery days. */
  history: ForecastHistoryDay[];
  shortageDays: number;
  /** byMonth: 12 values (Jan → Dec); byWeekday: 6 values (Mon → Sat); mean demand per delivery day. */
  seasonality: { byMonth: number[]; byWeekday: number[] };
  model: {
    features: string[];
    coefficients: number[];
    trainingDays: number;
    fallback: boolean;
    residualLow: number;
    residualHigh: number;
  };
}

export interface BacktestMethod { method: string; label: string; errors: { horizon: number; wmape: number }[] }

export interface BacktestShortage {
  productId: Id;
  productName: string;
  shortageDays: number;
  shortageLinesPct: number;
  demandRatioShortage?: number;
  demandRatioNormal?: number;
  arrivalsShortage?: number;
  arrivalsNormal?: number;
  arrivalsNormalMedian?: number;
}

/** The risk levels the engine would have given the day before, replayed on the test period, vs real shortages
 *  (shortage = a delivered line prepared below 50 % of the ordered quantity). */
export interface BacktestAlertSignal {
  signal: "stock_out" | "supplier" | "collapse_daily" | "collapse_all" | "forecast" | "known";
  label: string;
  alerts: number;
  hits: number;
  precision?: number;
  recall?: number;
  falsePerWeek?: number;
  /** The same, only on days the product was ordered (what a client could hear). */
  alertsOrdered: number;
  precisionOrdered?: number;
  falsePerWeekOrdered?: number;
}

export interface BacktestAlerts {
  from: IsoDate;
  to: IsoDate;
  productDays: number;
  shortages: number;
  weeks: number;
  /** % of product × days with a shortage. */
  baseRate?: number;
  levels: { level: RiskLevel; days: number; hits: number }[];
  /** % of "high" alerts followed by a shortage. */
  precisionHigh?: number;
  precisionMedium?: number;
  /** % of shortages announced high or medium. */
  recall?: number;
  recallHigh?: number;
  falseHighPerWeek?: number;
  falseMediumPerWeek?: number;
  /** What raised the "high" alerts (one alert can have several triggers). */
  triggers: { trigger: "collapse" | "supplier" | "supply"; label: string; alerts: number; hits: number }[];
  /** Each signal on its own (stock_out, supplier, collapse_daily, collapse_all, forecast, known = the voice agent's). */
  signals?: BacktestAlertSignal[];
  /** Product × days with at least one order, and the % of them with a shortage. */
  orderedDays?: number;
  baseRateOrdered?: number;
  /** What the real shortages looked like afterwards, and how many were announced (high or medium). */
  causes: { cause: "enough" | "partial" | "other"; label: string; shortages: number; announced: number }[];
  products: {
    productId: Id; productName: string; category: string; shortages: number;
    high: number; highHits: number; medium: number; mediumHits: number;
  }[];
}

export interface ForecastBacktest {
  today: IsoDate;
  trainEnd: IsoDate;
  testStart: IsoDate;
  testEnd: IsoDate;
  products: { id: Id; name: string }[];
  horizons: { horizon: number; label: string }[];
  methods: BacktestMethod[];
  best: { method: string; horizon: number; wmape: number };
  /** WMAPE of the next-6-delivery-days total. */
  weekTotal: { model: number; lastWeek: number };
  /** % of next-day test days inside the 10–90 % band. */
  intervalCoverage?: number;
  shortages: BacktestShortage[];
  alerts?: BacktestAlerts;
}
