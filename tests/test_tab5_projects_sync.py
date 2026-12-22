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


def _make_leaky_project_store(tmp_path: Path) -> tuple[Path, Path]:
    blobs = tmp_path / "cloud-blobs" / "acct"
    user = _write_blob(blobs, _pb_str(1, "请只显示真正的对话"))
    thinking = _write_blob(
        blobs,
        _pb_bytes(3, _pb_str(1, "The user wants tool calls hidden from the screen.")),
    )
    reply = "已经只保留真正的对话。"
    wrapped = _pb_bytes(1, _pb_bytes(1, _pb_str(1, reply)))
    tool_id = "call-aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee-0"
    assistant = _write_blob(
        blobs,
        _pb_bytes(
            2,
            _pb_bytes(55, wrapped + _pb_bytes(2, _pb_bytes(1, _pb_str(2, tool_id))))
            + _pb_str(57, tool_id),
        ),
    )
    tool_result = _write_blob(
        blobs,
        _pb_bytes(
            2,
            _pb_bytes(
                74,
                _pb_str(1, tool_id)
                + _pb_str(3, "Message sent to bc-worker. Transcript (truncated) written.")
                + _pb_str(5, "MST-10 · Tab5 会话真实数据"),
            ),
        ),
    )
    turn = _write_blob(
        blobs,
        _pb_bytes(
            1,
            bytes.fromhex(user)
            + bytes.fromhex(thinking)
            + bytes.fromhex(assistant)
            + bytes.fromhex(tool_result),
        ),
    )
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
        ("bc-proj-tab5-hide", "Tab5 隐藏内部内容", 1_700_000_400_000, "typhoon322/BiuPet"),
    )
    con.execute("INSERT INTO turns VALUES (1, 0, ?, ?, ?)", (turn, user, b""))
    con.commit()
    con.close()
    return index, blobs


def test_snapshot_hides_tool_internal_and_garbled_content(tmp_path: Path):
    from tab5_snapshot import build_snapshot

    index, blobs = _make_leaky_project_store(tmp_path)
    snap = build_snapshot(
        cursor_roots=[],
        grok_roots=[],
        codex_root=None,
        project_index=index,
        project_blobs=blobs,
        now=1_700_000_400,
    )
    assert snap["sessions"], "project chat missing from snapshot"
    joined = "\n".join(m["text"] for m in snap["sessions"][0]["messages"])
    assert "请只显示真正的对话" in joined
    assert "已经只保留真正的对话" in joined
    assert "The user wants" not in joined
    assert "Message sent" not in joined
    assert "Transcript" not in joined
    assert "MST-10" not in joined
    assert "call-" not in joined
    assert "&" not in joined
    assert "$" not in joined
    roles = [m["role"] for m in snap["sessions"][0]["messages"]]
    assert "tool" not in roles


def test_snapshot_hides_system_prompts_and_tool_names(tmp_path: Path):
    from tab5_snapshot import build_snapshot

    transcript = (
        tmp_path
        / "projects"
        / "Users-yanx-ESP32-CodexPet"
        / "agent-transcripts"
        / "abcd1234-1111-2222-3333-444444444444"
        / "abcd1234-1111-2222-3333-444444444444.jsonl"
    )
    transcript.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "role": "user",
            "message": {
                "content": [
                    {
                        "type": "text",
                        "text": "<user_query>\n屏幕上只留对话\n</user_query>",
                    }
                ]
            },
        },
        {
            "role": "assistant",
            "message": {
                "content": [
                    {"type": "text", "text": "工具调用不会再显示。"},
                    {"type": "tool_use", "name": "Read"},
                ]
            },
        },
        {
            "role": "user",
            "message": {
                "content": [
                    {
                        "type": "text",
                        "text": "Execute the selected diff-tab commit-and-push action.",
                    }
                ]
            },
        },
        {
            "role": "assistant",
            "message": {"content": [{"type": "text", "text": "已按对话显示。"}]},
        },
    ]
    transcript.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    snap = build_snapshot(
        cursor_roots=[tmp_path / "projects"],
        grok_roots=[],
        codex_root=None,
        now=1_700_000_500,
    )
    joined = "\n".join(m["text"] for m in snap["sessions"][0]["messages"])
    assert "屏幕上只留对话" in joined
    assert "工具调用不会再显示" in joined
    assert "已按对话显示" in joined
    assert "Execute the selected" not in joined
    assert "Read" not in [m["text"] for m in snap["sessions"][0]["messages"]]
    assert all(m["role"] != "tool" for m in snap["sessions"][0]["messages"])
