"""Read-only host for the original forecast routes, isolated from the ERP and voice services."""
import asyncio
import json
import logging
import os
import sqlite3
from collections import OrderedDict
from contextlib import asynccontextmanager, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

# The kit initializes its private SQLite mirror when crud is imported. Its only
# writable connection belongs to this worker, even if the parent supplied DB_PATH.
_scratch = TemporaryDirectory(prefix="previsions-")
os.environ["DB_PATH"] = str(Path(_scratch.name) / "mirror.db")

from app import crud
from app.core import db
from app.core.errors import HttpError
from app.main import business_error, invalid_request
from app.routers.forecast import router
from app.services.forecast import shortage_outlook
from app.services.forecast_backtest import InsufficientHistory, backtest


class ForecastSource:
    """Publish one consistent ERP generation to the original model's in-memory tables."""

    def __init__(self, connection):
        self.connection = connection
        self.lock = Lock()
        self.version = None
        self.responses = OrderedDict()

    def refresh(self):
        conn = self.connection
        version = conn.execute("PRAGMA data_version").fetchone()[0]
        if self.version == version:
            return
        tables = (crud.products, crud.orders, crud.lots, crud.stock_movements,
                  crud.purchase_orders, crud.supplier_events)
        conn.execute("BEGIN")
        try:
            meta = json.loads(conn.execute("SELECT value FROM meta WHERE key='meta'").fetchone()[0])
            snapshots = [{key: json.loads(raw) for key, raw in conn.execute(
                f"SELECT id, data FROM {table.table.name} ORDER BY rowid"
            )} for table in tables]
        finally:
            conn.rollback()
        # All four upstream routes run synchronously on this worker's event loop.
        # There is no await between publication and the version change.
        with self.lock:
            for table, rows in zip(tables, snapshots):
                table.table.rows = rows
            db.set_meta(meta)  # bumps the derived-view caches in the private mirror
            self.responses = OrderedDict()
            self.version = version

    def warm_replay(self):
        with self.lock:
            try:
                backtest()
            except InsufficientHistory:
                pass
            except Exception:
                logging.getLogger("uvicorn.error").exception("Forecast warm-up failed")


@asynccontextmanager
async def lifespan(app):
    uri = Path(os.environ["FORECAST_DB_PATH"]).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as connection:
        connection.execute("PRAGMA query_only=ON")
        app.state.source = ForecastSource(connection)
        app.state.source.refresh()
        shortage_outlook(horizon=14)
        warmup = asyncio.create_task(asyncio.to_thread(app.state.source.warm_replay))
        try:
            yield
        finally:
            await warmup


app = FastAPI(title="Prévisions", lifespan=lifespan)
app.include_router(router)
app.add_exception_handler(HttpError, business_error)
app.add_exception_handler(RequestValidationError, invalid_request)


@app.middleware("http")
async def current_snapshot(request, call_next):
    try:
        request.app.state.source.refresh()
    except (sqlite3.Error, ValueError, TypeError):
        return JSONResponse({"error": {"code": "unavailable", "message": "Source ERP indisponible."}},
                            status_code=503)
    return await call_next(request)
