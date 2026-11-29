"""Persist a turn before delivery. ERP deduplicates retries on turnId."""
import asyncio
import json
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from app.config import REPO_ROOT, env
from app.tools import ErpClient, ToolContext
from app.tools.calls import record_voice_turn

PATH = Path(env("AI_OUTBOX_PATH", str(REPO_ROOT / "apps/ai/data/voice-outbox.db")))
log = logging.getLogger(__name__)


def database():
    PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(PATH)
    db.execute("CREATE TABLE IF NOT EXISTS pending (id TEXT PRIMARY KEY, actor TEXT, payload TEXT NOT NULL)")
    return db


async def deliver(record, actor_name):
    ctx = ToolContext(erp=ErpClient("voice_agent", actor_name), actor="voice_agent")
    await asyncio.wait_for(record_voice_turn.fn(ctx, record), 3)


async def persist_turn(record, actor_name=None):
    try:
        with closing(database()) as db, db:
            db.execute("INSERT OR IGNORE INTO pending VALUES (?,?,?)", (record["turnId"], actor_name, json.dumps(record)))
    except (sqlite3.Error, OSError):
        log.error("Voice audit storage unavailable for %s", record["turnId"])
    try:
        await deliver(record, actor_name)
    except Exception:
        return  # The recovery worker replays the same identifier.
    try:
        with closing(database()) as db, db:
            db.execute("DELETE FROM pending WHERE id=?", (record["turnId"],))
    except (sqlite3.Error, OSError):
        log.warning("Voice audit cleanup pending for %s", record["turnId"])


async def flush_pending():
    with closing(database()) as db:
        rows = db.execute("SELECT id,actor,payload FROM pending ORDER BY rowid LIMIT 32").fetchall()
    for key, actor, payload in rows:
        await deliver(json.loads(payload), actor)
        with closing(database()) as db, db:
            db.execute("DELETE FROM pending WHERE id=?", (key,))


async def retry_pending():
    while True:
        await asyncio.sleep(10)
        try:
            await flush_pending()
        except Exception as exc:
            log.warning("Voice audit replay waiting (%s)", type(exc).__name__)
