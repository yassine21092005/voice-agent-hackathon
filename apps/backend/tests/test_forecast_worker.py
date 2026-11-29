"""Use an isolated interpreter and a temporary ERP file, including when run with the full suite."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


def exercise(directory):
    from fastapi.testclient import TestClient
    from app.previsions_main import app

    source = Path(directory) / "source.db"
    os.environ["FORECAST_DB_PATH"] = str(source)
    fixture = json.loads(Path("app/core/dev_fixture.json").read_text("utf-8"))
    with sqlite3.connect(source) as writer:
        writer.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
        writer.execute("INSERT INTO meta VALUES ('meta', ?)", (json.dumps(fixture["meta"]),))
        for name in ("products", "orders", "lots", "stock_movements", "purchase_orders", "supplier_events"):
            writer.execute(f"CREATE TABLE {name}(id TEXT PRIMARY KEY, data TEXT)")
        writer.commit()
        with TestClient(app) as client:
            url = "/api/forecast/shortages"
            assert client.get(url).json()["items"] == []
            assert len(app.state.source.responses) == 1
            assert client.get(url).json()["items"] == []
            assert client.get(url + "?horizon=15").status_code == 400
            assert len(app.state.source.responses) == 1
            before = writer.execute("PRAGMA data_version").fetchone()
            product = fixture["products"][0]
            writer.execute("INSERT INTO products VALUES (?, ?)", (product["id"], json.dumps(product)))
            writer.commit()
            assert client.get(url).json()["items"][0]["productId"] == product["id"]
            assert client.get("/api/forecast/backtest").status_code == 204
            assert writer.execute("PRAGMA data_version").fetchone() == before


class ForecastWorkerTest(unittest.TestCase):
    def test_empty_refresh_and_read_only_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(__file__).resolve().parents[1]
            subprocess.run([sys.executable, __file__, tmp], cwd=root,
                           env={**os.environ, "PYTHONPATH": str(root)}, check=True)


if __name__ == "__main__":
    exercise(sys.argv[1])
