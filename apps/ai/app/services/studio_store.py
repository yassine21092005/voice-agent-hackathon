"""Private, bounded training history; the ERP database is never opened here."""

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from fastapi import HTTPException

ROOT = Path(os.getenv("STUDIO_DIR", str(Path(os.getenv("AI_OUTBOX_PATH", "logs/turns.db")).parent / "studio")))
RETENTION = 7 * 86400


@contextmanager
def database():
    ROOT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(ROOT / "training.sqlite", timeout=2)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS history(owner TEXT,id TEXT,at REAL,data TEXT,PRIMARY KEY(owner,id))")
            db.execute("CREATE TABLE IF NOT EXISTS usage(bucket TEXT,at REAL)")
            db.execute(
                "CREATE TABLE IF NOT EXISTS sandbox_stock(room TEXT,id TEXT PRIMARY KEY,qty REAL,until REAL,sold INTEGER)"
            )
            db.execute("DELETE FROM sandbox_stock WHERE until <= ?", (time.time(),))
            db.execute("CREATE TABLE IF NOT EXISTS ticket(id TEXT PRIMARY KEY,owner TEXT,at REAL,data TEXT)")
            db.execute("DELETE FROM history WHERE at < ?", (time.time() - RETENTION,))
            db.execute("DELETE FROM usage WHERE at < ?", (time.time() - 3600,))
            db.execute("DELETE FROM ticket WHERE at < ?", (time.time() - 60,))
            yield db
    finally:
        db.close()


def reserve(room, call_id, qty, capacity, *, confirm=False):
    """SQLite serializes read/check/hold; this ledger never changes an ERP row."""
    with database() as db:
        existing = db.execute("SELECT qty,sold FROM sandbox_stock WHERE room=? AND id=?", (room, call_id)).fetchone()
        if confirm and (not existing or existing[0] != qty):
            return False
        others = db.execute(
            "SELECT COALESCE(SUM(qty),0) FROM sandbox_stock WHERE room=? AND id<>?", (room, call_id)
        ).fetchone()[0]
        if qty <= 0 or others + qty > capacity + 1e-9:
            return False
        ttl = 900 if confirm else 50
        db.execute(
            "INSERT OR REPLACE INTO sandbox_stock VALUES(?,?,?,?,?)",
            (room, call_id, qty, time.time() + ttl, int(confirm)),
        )
        return True


def release(call_id):
    with database() as db:
        db.execute("DELETE FROM sandbox_stock WHERE id=? AND sold=0", (call_id,))


def quota(owner, host, action, maximum):
    with database() as db:
        buckets = [(f"{owner}:{action}", maximum), (f"{host}:{action}", maximum * 5)]
        for key, cap in buckets:
            count = db.execute("SELECT count(*) FROM usage WHERE bucket=?", (key,)).fetchone()[0]
            if count >= cap:
                raise HTTPException(429, "Limite horaire atteinte. Réessayez plus tard.")
            db.execute("INSERT INTO usage VALUES(?,?)", (key, time.time()))


def save(owner, samples):
    with database() as db:
        db.executemany(
            "INSERT OR REPLACE INTO history VALUES(?,?,?,?)",
            [(owner, s.id, time.time(), s.model_dump_json()) for s in samples],
        )


def history(owner, sample_id=None):
    with database() as db:
        if sample_id:
            row = db.execute("SELECT data FROM history WHERE owner=? AND id=?", (owner, sample_id)).fetchone()
            if not row:
                raise HTTPException(404, "Essai introuvable.")
            return json.loads(row[0])
        return [
            json.loads(r[0])
            for r in db.execute("SELECT data FROM history WHERE owner=? ORDER BY at DESC LIMIT 120", (owner,))
        ]


def ticket(key, owner, data=None):
    with database() as db:
        if data is not None:
            db.execute("INSERT INTO ticket VALUES(?,?,?,?)", (key, owner, time.time(), json.dumps(data)))
        else:
            row = db.execute("DELETE FROM ticket WHERE id=? AND owner=? RETURNING data", (key, owner)).fetchone()
            return json.loads(row[0]) if row else None
