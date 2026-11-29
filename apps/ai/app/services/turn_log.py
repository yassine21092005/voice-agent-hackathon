"""
One JSON line per voice turn in TURN_LOG_DIR (default apps/ai/logs/, git-ignored): timings, tools, tokens.
For the "Mesures" section of DECISIONS.md: median of `firstAudioMs` (end of speech → first sound, filler included),
`answerAudioMs` (→ first sound of the real answer), tools and tokens per turn. TURN_LOG_DIR=off disables it.

The file name uses the real date (it is an operations log, not business data).
"""

import json
import traceback
from datetime import UTC, datetime

from app.config import settings


def write(record: dict) -> None:
    """Append one record. Never raises: a full disk must not break a call."""
    folder = settings.turn_log_dir
    if folder is None:
        return
    now = datetime.now(UTC)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        line = json.dumps({"at": now.isoformat(timespec="milliseconds"), **record}, ensure_ascii=False)
        with open(folder / f"turns-{now.date().isoformat()}.jsonl", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        print("[turn_log] écriture impossible :", flush=True)
        traceback.print_exc()
