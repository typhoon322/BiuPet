"""Projects chats must appear in Tab5 snapshots."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))


def _varint(n: int) -> bytes:
    out = bytearray()
    while n > 0x7F:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def _pb_str(field: int, text: str) -> bytes:
    raw = text.encode("utf-8")
    return _varint((field << 3) | 2) + _varint(len(raw)) + raw


def _pb_bytes(field: int, raw: bytes) -> bytes:
    return _varint((field << 3) | 2) + _varint(len(raw)) + raw


def _write_blob(root: Path, data: bytes) -> str:
    digest = hashlib.sha256(data).hexdigest()
    path = root / digest[:2] / digest
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return digest


def _make_project_store(tmp_path: Path) -> tuple[Path, Path]:
    blobs = tmp_path / "cloud-blobs" / "acct"
    user = _write_blob(blobs, _pb_str(1, "请看 **Projects** 同步"))
    agent = _write_blob(blobs, _pb_bytes(1, _pb_str(1, "已经从 Projects 读到会话。")))
    turn = _write_blob(blobs, _pb_bytes(1, bytes.fromhex(user) + bytes.fromhex(agent)))
    index = tmp_path / "molten-search-index.sqlite"
    con = sqlite3.connect(index)
    con.executescript(
        """
        CREATE TABLE sessions (
          id INTEGER PRIMARY KEY,
          session_id TEXT NOT NULL UNIQUE,
          host TEXT NOT NULL,
          root TEXT NOT NULL,
          title TEXT NOT NULL,
          updated_at INTEGER NOT NULL,
          workspace TEXT NOT NULL,
          project INTEGER NOT NULL,
          pr_url TEXT NOT NULL,
          side_chat INTEGER NOT NULL,
          branches TEXT NOT NULL
        );
        CREATE TABLE turns (
          session INTEGER NOT NULL,
          turn INTEGER NOT NULL,
          blob TEXT NOT NULL,
          user TEXT NOT NULL,
          steps BLOB NOT NULL,
          PRIMARY KEY (session, turn)
        );
        """
    )
    con.execute(
        "INSERT INTO sessions VALUES (1, ?, '', '', ?, ?, ?, 1, '', 0, '')",
        ("bc-proj-tab5-sync", "Tab5 应用开发", 1_700_000_300_000, "typhoon322/BiuPet"),
    )
    con.execute(
        "INSERT INTO turns VALUES (1, 0, ?, ?, ?)",
        (turn, user, b""),
    )
    con.commit()
    con.close()
    return index, blobs


def test_snapshot_includes_project_chat_with_markdown(tmp_path: Path):
    from tab5_snapshot import build_snapshot

    index, blobs = _make_project_store(tmp_path)
    snap = build_snapshot(
        cursor_roots=[],
        grok_roots=[],
        codex_root=None,
        project_index=index,
        project_blobs=blobs,
        now=1_700_000_300,
    )
    assert snap["sessions"], "project chat missing from snapshot"
    session = snap["sessions"][0]
    assert "Tab5" in session["title"]
    texts = [m["text"] for m in session["messages"]]
    joined = "\n".join(texts)
    assert "**Projects**" in joined
    assert "已经从 Projects 读到会话" in joined
    assert any(m["role"] == "user" for m in session["messages"])
    assert any(m["role"] == "agent" for m in session["messages"])


def test_clean_text_keeps_markdown_and_newlines():
    from tab5_snapshot import _clean_text

    text = _clean_text("标题\n\n这是 **加粗** 和 `代码`\n- 一项")
    assert "**加粗**" in text
    assert "`代码`" in text
    assert "\n" in text
