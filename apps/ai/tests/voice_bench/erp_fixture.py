"""Boot the real ERP on a small, owned, disposable database."""
import json
import os
from pathlib import Path

assert os.environ.get("DB_PATH") == "/tmp/voice-benchmark.db"
assert not Path(os.environ["DB_PATH"]).exists()
from app.core.datapack import DEV_FIXTURE, write_pack

pack = json.loads(DEV_FIXTURE.read_text("utf-8"))
product = pack["products"][0]
pack["products"].append(dict(product, id="prd_0088", sku="RASC-TEST", name="Rascasse rouge de roche", aliases=["rascasse"]))
if os.getenv("VOICE_BENCH_DIAGNOSTICS") == "1":
    # The caller says "loup"; two distinct references genuinely share this alias.
    pack["products"].append(dict(product, id="prd_0089", sku="BAR-LARGE-TEST",
                                 name="Bar de ligne grand calibre", aliases=["loup","bar"]))
# No lots for the rascasse SKU; two other whole-fish references have deliverable stock.
pack["meta"]["company"] = "Banc vocal fictif"
write_pack(pack)
os.execlp("uvicorn", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "4000", "--no-access-log")
