"""Durable staff handoffs and per-turn records. A retry uses the same turn id."""
from itertools import islice

from app import crud
from app.core.activity import Ctx, now
from app.core.db import Doc, transactional


@transactional
def record(ctx: Ctx, data: Doc) -> Doc:
    key = data["turnId"]
    existing = crud.voice_turns.get(key)
    if existing:
        return existing
    return crud.voice_turns.put({**data, "id": key, "at": now(), "actor": ctx.actor, "resolved": False})


def recent(pending: bool, session_id: str | None, limit: int) -> list[Doc]:
    rows = (row for row in reversed(crud.voice_turns.rows.values())
            if (not session_id or row["sessionId"] == session_id)
            and (not pending or (row.get("reason") and not row["resolved"])))
    return list(islice(rows, limit))


@transactional
def resolve(ctx: Ctx, turn_id: str) -> Doc:
    turn = crud.voice_turns.require(turn_id)
    return crud.voice_turns.put({**turn, "resolved": True, "resolvedBy": ctx.actor_name or ctx.actor, "resolvedAt": now()})
