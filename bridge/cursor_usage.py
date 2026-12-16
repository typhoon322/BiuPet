"""Best-effort Cursor usage/quota text for the pet balance row."""
from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

log = logging.getLogger("cursor-usage")


def read_cursor_usage_text() -> str | None:
    """Return a short display string, or None if no stable local signal."""
    db = Path.home() / ".cursor" / "ai-tracking" / "ai-code-tracking.db"
    if db.exists():
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            try:
                cols = {
                    r[1]
                    for r in con.execute("PRAGMA table_info(conversation_summaries)").fetchall()
                }
                if "tokenCount" in cols or "totalTokens" in cols:
                    col = "tokenCount" if "tokenCount" in cols else "totalTokens"
                    row = con.execute(
                        f"SELECT COALESCE(SUM({col}),0) FROM conversation_summaries"
                    ).fetchone()
                    if row:
                        return str(int(row[0]))
            finally:
                con.close()
        except Exception as e:
            log.debug("ai-tracking probe failed: %s", e)

    drop = Path.home() / ".cursor" / "agentpet-usage.json"
    if drop.exists():
        try:
            data = json.loads(drop.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("usage"):
                return str(data["usage"])[:12]
        except Exception as e:
            log.debug("usage drop file failed: %s", e)
    return None