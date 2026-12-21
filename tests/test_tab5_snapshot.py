"""Tab5 conversation snapshot from local Cursor/Grok/Codex transcripts."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))

from tab5_snapshot import build_snapshot, encode_frame  # noqa: E402


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def test_cursor_transcript_becomes_session_with_messages(tmp_path: Path):
    transcript = (
        tmp_path
        / "projects"
        / "Users-yanx-ESP32-CodexPet"
        / "agent-transcripts"
        / "abcd1234-1111-2222-3333-444444444444"
        / "abcd1234-1111-2222-3333-444444444444.jsonl"
    )
    _write_jsonl(
        transcript,
        [
            {
                "role": "user",
                "message": {
                    "content": [
                        {
                            "type": "text",
                            "text": "<user_query>\n显示出来了，开始做真实数据吧\n</user_query>",
                        }
                    ]
                },
            },
            {
                "role": "assistant",
                "message": {
                    "content": [
                        {"type": "text", "text": "先接上本机真实会话。"},
                        {"type": "tool_use", "name": "Read"},
                    ]
                },
            },
        ],
    )

    snap = build_snapshot(cursor_roots=[tmp_path / "projects"], grok_roots=[], codex_root=None, now=1_700_000_000)
    assert snap["v"] == 1
    assert len(snap["sessions"]) == 1
    session = snap["sessions"][0]
    assert session["id"] == "abcd1234"
    assert "CodexPet" in session["title"]
    assert session["preview"]
    assert "真实数据" in session["preview"] or "真实会话" in session["preview"]
    roles = [m["role"] for m in session["messages"]]
    texts = [m["text"] for m in session["messages"]]
    assert "user" in roles
    assert "agent" in roles
    assert any("真实数据" in t for t in texts)
    assert any("真实会话" in t for t in texts)
    assert all(len(m["text"]) <= 511 for m in session["messages"])
    assert all(len(session["id"]) <= 31 for session in snap["sessions"])


def test_skips_subagent_transcripts_and_limits_sessions(tmp_path: Path):
    root = tmp_path / "projects"
    for i in range(10):
        sid = f"{i:08d}-aaaa-bbbb-cccc-ddddeeeeffff"
        path = root / "proj" / "agent-transcripts" / sid / f"{sid}.jsonl"
        _write_jsonl(
            path,
            [{"role": "user", "message": {"content": [{"type": "text", "text": f"task {i}"}]}}],
        )
    sub = root / "proj" / "agent-transcripts" / "00000000-aaaa-bbbb-cccc-ddddeeeeffff" / "subagents" / "sub.jsonl"
    _write_jsonl(sub, [{"role": "user", "message": {"content": [{"type": "text", "text": "subagent"}]}}])

    snap = build_snapshot(cursor_roots=[root], grok_roots=[], codex_root=None, now=1_700_000_100)
    assert 1 <= len(snap["sessions"]) <= 8
    blob = json.dumps(snap, ensure_ascii=False)
    assert "subagent" not in blob
    total_msgs = sum(len(s["messages"]) for s in snap["sessions"])
    assert total_msgs <= 32


def test_codex_rollout_skips_developer_and_keeps_user_agent(tmp_path: Path):
    day = tmp_path / "sessions" / "2026" / "08" / "14"
    path = day / "rollout-2026-08-14T01-39-17-019ffc34-f7cf-7302-b870-25bfda7b37cf.jsonl"
    _write_jsonl(
        path,
        [
            {
                "type": "session_meta",
                "payload": {"cwd": "/Users/yanx/ESP32/CodexPet", "session_id": "019ffc34-f7cf-7302-b870-25bfda7b37cf"},
            },
            {
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "developer",
                    "content": [{"type": "input_text", "text": "secret system prompt"}],
                },
            },
            {
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": "把宠物接到 Codex"}],
                },
            },
            {
                "type": "response_item",
                "payload": {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "先读现有 bridge。"}],
                },
            },
        ],
    )
    snap = build_snapshot(cursor_roots=[], grok_roots=[], codex_root=tmp_path / "sessions", now=1_700_000_200)
    assert len(snap["sessions"]) == 1
    session = snap["sessions"][0]
    assert session["id"].startswith("cx")
    texts = " ".join(m["text"] for m in session["messages"])
    assert "把宠物接到 Codex" in texts
    assert "先读现有 bridge" in texts
    assert "secret system prompt" not in texts


def test_encode_frame_is_single_prefixed_line():
    snap = {"v": 1, "status": "已连接", "sessions": []}
    frame = encode_frame(snap)
    assert frame.startswith(b"TAB5SNAP:")
    assert frame.endswith(b"\n")
    assert frame.count(b"\n") == 1
    payload = json.loads(frame[len(b"TAB5SNAP:") : -1].decode("utf-8"))
    assert payload["v"] == 1
