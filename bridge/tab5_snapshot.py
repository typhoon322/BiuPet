"""Build a Tab5 conversation snapshot from local agent transcripts."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from tab5_projects import load_project_sessions
from tab5_speech import inbox_session

SESSION_MAX = 8
MESSAGE_MAX = 32
MESSAGES_PER_SESSION = 4
TEXT_MAX = 511
ID_MAX = 31
TITLE_MAX = 63
PREVIEW_MAX = 95
WORKING_SEC = 120

_USER_QUERY_RE = re.compile(
    r"<user_query>\s*(.*?)\s*</user_query>", re.DOTALL | re.IGNORECASE
)
_TAG_RE = re.compile(r"<[^>]+>")


def encode_frame(snapshot: dict[str, Any]) -> bytes:
    payload = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    return b"TAB5SNAP:" + payload.encode("utf-8") + b"\n"


def default_roots() -> dict[str, Any]:
    home = Path.home()
    return {
        "cursor_roots": [home / ".cursor" / "projects"],
        "grok_roots": [home / ".grok" / "agent-host-daemon" / "projects"],
        "codex_root": home / ".codex" / "sessions",
    }


def build_snapshot(
    cursor_roots: list[Path] | None = None,
    grok_roots: list[Path] | None = None,
    codex_root: Path | None = None,
    now: float | None = None,
    project_index: Path | None = None,
    project_blobs: Path | None = None,
) -> dict[str, Any]:
    defaults = default_roots()
    use_default_roots = cursor_roots is None and grok_roots is None and project_index is None
    cursor_roots = list(defaults["cursor_roots"] if cursor_roots is None else cursor_roots)
    grok_roots = list(defaults["grok_roots"] if grok_roots is None else grok_roots)
    if codex_root is None and use_default_roots:
        codex_root = defaults["codex_root"]
    now = time.time() if now is None else now

    files: list[tuple[float, str, Path]] = []
    for root in cursor_roots:
        files.extend(_iter_agent_transcripts(root, "cursor"))
    for root in grok_roots:
        files.extend(_iter_agent_transcripts(root, "grok"))
    if codex_root is not None:
        files.extend(_iter_codex_rollouts(codex_root))
    files.sort(key=lambda item: item[0], reverse=True)

    parsed_sessions: list[tuple[float, dict[str, Any]]] = []
    if project_index is not None or use_default_roots:
        for parsed in load_project_sessions(
            index_path=project_index,
            blobs_root=project_blobs,
            now=now,
            working_sec=WORKING_SEC,
            text_max=TEXT_MAX,
            title_max=TITLE_MAX,
            preview_max=PREVIEW_MAX,
            messages_per_session=MESSAGES_PER_SESSION,
        ):
            parsed["preview"] = _clean_text(parsed.get("preview", ""))[:PREVIEW_MAX]
            cleaned_msgs = []
            for msg in parsed.get("messages", []):
                text = _clean_text(msg.get("text", ""))
                if text:
                    cleaned_msgs.append({"role": msg["role"], "text": text})
            if not cleaned_msgs:
                continue
            parsed["messages"] = cleaned_msgs[-MESSAGES_PER_SESSION:]
            parsed_sessions.append((float(parsed.get("_mtime") or parsed["updated_at"]), parsed))

    transcript_count = 0
    for mtime, kind, path in files:
        if transcript_count >= SESSION_MAX:
            break
        parsed = _parse_codex(path) if kind == "codex" else _parse_agent(path)
        if parsed is None:
            continue
        parsed_sessions.append((mtime, parsed))
        transcript_count += 1
    parsed_sessions.sort(key=lambda item: item[0], reverse=True)
    if use_default_roots:
        local = inbox_session(now=now)
        if local is not None:
            parsed_sessions.insert(0, (float(local["_mtime"]), local))

    sessions: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    remaining = MESSAGE_MAX
    any_working = False
    for mtime, parsed in parsed_sessions:
        if len(sessions) >= SESSION_MAX or remaining <= 0:
            break
        sid = _unique_id(parsed["id"], used_ids)
        used_ids.add(sid)
        visible = [msg for msg in parsed["messages"] if msg["role"] != "tool"]
        if not visible:
            continue
        pool = visible
        take = min(MESSAGES_PER_SESSION, remaining, len(pool))
        messages = pool[-take:] if take else []
        remaining -= len(messages)
        status = "working" if now - mtime <= WORKING_SEC else parsed["status"]
        if status == "working":
            any_working = True
        sessions.append(
            {
                "id": sid,
                "title": parsed["title"][:TITLE_MAX],
                "status": status,
                "updated_at": int(mtime),
                "preview": parsed["preview"][:PREVIEW_MAX],
                "messages": [
                    {
                        "id": f"{sid}-{i}",
                        "role": msg["role"],
                        "text": msg["text"][:TEXT_MAX],
                        "created_at": int(mtime),
                    }
                    for i, msg in enumerate(messages, start=1)
                ],
            }
        )

    if not sessions:
        link = "暂无会话"
    elif any_working:
        link = "工作中"
    else:
        link = "已连接"
    return {"v": 1, "status": link, "sessions": sessions}


def _iter_agent_transcripts(root: Path, kind: str) -> list[tuple[float, str, Path]]:
    out: list[tuple[float, str, Path]] = []
    if not root.exists():
        return out
    for path in root.glob("**/agent-transcripts/**/*.jsonl"):
        if "subagents" in path.parts:
            continue
        try:
            out.append((path.stat().st_mtime, kind, path))
        except OSError:
            continue
    return out


def _iter_codex_rollouts(root: Path) -> list[tuple[float, str, Path]]:
    out: list[tuple[float, str, Path]] = []
    if not root.exists():
        return out
    for path in root.glob("**/rollout-*.jsonl"):
        try:
            out.append((path.stat().st_mtime, "codex", path))
        except OSError:
            continue
    return out


def _unique_id(raw: str, used: set[str]) -> str:
    base = re.sub(r"[^A-Za-z0-9_-]", "", raw)[:ID_MAX] or "session"
    if base not in used:
        return base
    for i in range(2, 100):
        suffix = f"-{i}"
        cand = (base[: ID_MAX - len(suffix)] + suffix)
        if cand not in used:
            return cand
    return base[:ID_MAX]


def _workspace_title(path: Path) -> str:
    parts = path.parts
    for i, part in enumerate(parts):
        if part == "projects" and i + 1 < len(parts):
            slug = parts[i + 1]
            if slug.startswith("Users-yanx-"):
                slug = slug[len("Users-yanx-") :]
            return slug[:TITLE_MAX] or "session"
        if part == "sessions":
            return "Codex"
    return path.parent.name[:TITLE_MAX] or "session"


def _display_text(text: str, role: str) -> bool:
    stripped = (text or "").strip()
    if not stripped:
        return False
    hidden = (
        "Execute the selected",
        "Message sent",
        "Transcript",
        "The user ",
        "The worker",
        "call-",
        "MST-",
    )
    if stripped.startswith(hidden) or stripped.startswith("<"):
        return False
    if role == "assistant" and "Read" == stripped:
        return False
    return True


def _clean_text(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    match = _USER_QUERY_RE.search(text)
    if match:
        text = match.group(1).strip()
    text = _TAG_RE.sub(" ", text)
    text = "".join(ch for ch in text if ch in "\n\t" or ord(ch) >= 32)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:TEXT_MAX]


def _content_items(message: Any) -> list[dict[str, Any]]:
    if not isinstance(message, dict):
        return []
    content = message.get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if isinstance(content, list):
        return [item for item in content if isinstance(item, dict)]
    return []


def _parse_agent(path: Path) -> dict[str, Any] | None:
    messages: list[dict[str, str]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                role = rec.get("role")
                if role not in ("user", "assistant"):
                    continue
                for item in _content_items(rec.get("message")):
                    itype = item.get("type")
                    if itype == "text" and isinstance(item.get("text"), str):
                        text = _clean_text(item["text"])
                        if not text or not _display_text(text, role):
                            continue
                        messages.append(
                            {"role": "user" if role == "user" else "agent", "text": text}
                        )
    except OSError:
        return None
    if not messages:
        return None
    preview = ""
    for msg in reversed(messages):
        if msg["role"] != "tool":
            preview = msg["text"]
            break
    if not preview:
        preview = messages[-1]["text"]
    stem = path.stem
    return {
        "id": stem.replace("-", "")[:8] or stem[:8],
        "title": _workspace_title(path),
        "status": "idle",
        "preview": preview,
        "messages": messages,
    }


def _codex_text(content: Any) -> str:
    parts: list[str] = []
    if isinstance(content, str):
        parts.append(content)
    elif isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
            elif isinstance(item, str):
                parts.append(item)
    return _clean_text("\n".join(parts))


def _parse_codex(path: Path) -> dict[str, Any] | None:
    messages: list[dict[str, str]] = []
    title = "Codex"
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                payload = rec.get("payload") if isinstance(rec.get("payload"), dict) else {}
                if rec.get("type") == "session_meta":
                    cwd = payload.get("cwd")
                    if isinstance(cwd, str) and cwd:
                        title = Path(cwd).name or title
                    continue
                if rec.get("type") != "response_item" or payload.get("type") != "message":
                    if rec.get("type") == "response_item" and payload.get("type") in (
                        "function_call",
                        "custom_tool_call",
                    ):
                        name = str(payload.get("name") or payload.get("type") or "tool")
                        messages.append({"role": "tool", "text": name[:TEXT_MAX]})
                    continue
                role = payload.get("role")
                if role not in ("user", "assistant"):
                    continue
                text = _codex_text(payload.get("content"))
                if not text:
                    continue
                if text.startswith("environment_context") or "Codex desktop context" in text:
                    continue
                if not _display_text(text, role):
                    continue
                messages.append({"role": "user" if role == "user" else "agent", "text": text})
    except OSError:
        return None
    if not messages:
        return None
    preview = ""
    for msg in reversed(messages):
        if msg["role"] != "tool":
            preview = msg["text"]
            break
    stem = path.stem
    raw_id = stem[len("rollout-") :] if stem.startswith("rollout-") else stem
    compact = re.sub(r"[^A-Za-z0-9]", "", raw_id)
    return {
        "id": ("cx" + compact[-8:])[:ID_MAX],
        "title": title[:TITLE_MAX],
        "status": "idle",
        "preview": preview or messages[-1]["text"],
        "messages": messages,
    }


if __name__ == "__main__":
    snap = build_snapshot()
    print(json.dumps(snap, ensure_ascii=False, indent=2))
    print("bytes", len(encode_frame(snap)), file=os.sys.stderr)
