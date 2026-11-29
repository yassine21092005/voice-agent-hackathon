"""/api/forecast: demand forecast, shortage risk, backtest."""

from fastapi import APIRouter, Query, Response

from app.services.forecast_http import ForecastRoute
from app.schemas.forecast import ForecastBacktest, ProductForecast, ShortageOutlook, ShortageRisk
from app.services import forecast, forecast_backtest
from app.services.forecast_model import MAX_HORIZON

router = APIRouter(prefix="/api/forecast", tags=["forecast"], route_class=ForecastRoute)

DateQuery = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$", description="Delivery day (default: the next one after meta.today)")


@router.get("/shortages", response_model=ShortageOutlook)
async def shortage_outlook(date: str | None = DateQuery, horizon: int = Query(7, ge=1, le=MAX_HORIZON)):
    """Every active product: risk on `date` + one level per delivery day over `horizon`, riskiest first."""
    return forecast.shortage_outlook(date, horizon)


@router.get("/backtest", response_model=ForecastBacktest, responses={204: {"description": "Insufficient history"}})
async def forecast_backtest_results():
    """Errors (WMAPE) of each method per horizon on the last 6 months + what happens on rock-fish shortage days."""
    try:
        return forecast_backtest.backtest()
    except forecast_backtest.InsufficientHistory:
        return Response(status_code=204)


@router.get("/products/{id}/risk", response_model=ShortageRisk)
async def product_shortage_risk(id: str, date: str | None = DateQuery):
    """Shortage risk of one product on one delivery day (small: what the voice agent reads)."""
    return forecast.shortage_risk(id, date)


@router.get("/products/{id}", response_model=ProductForecast)
async def product_forecast(id: str, date: str | None = DateQuery, horizon: int = Query(7, ge=1, le=MAX_HORIZON)):
    """Forecast + risk per day from `date`, 90 days of history, seasonality, model coefficients."""
    return forecast.product_forecast(id, date, horizon)
