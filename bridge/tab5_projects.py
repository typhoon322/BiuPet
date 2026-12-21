"""Read Cursor/Grok Projects chats from the local molten store."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

SKIP_PREFIXES = (
    "call-",
    "fc_",
    "bc-",
    "<timestamp",
    "<system_notification",
    "<system_reminder",
    "<user_query",
    "Message from worker",
    "Message sent",
    "Transcript",
    "coordinator-turn",
    "background-task",
    "The user ",
    "The worker",
    "Worker is",
    "A task is here",
    "Execute the selected",
    "Close the loop",
    "Short close",
    "Report the cause",
    "MST-",
)
_HEX_RE = re.compile(r"^[0-9a-fA-F-]{20,}$")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def default_project_paths() -> tuple[Path, Path | None]:
    molten = Path.home() / "Library" / "Application Support" / "Cursor" / "molten"
    index = molten / "molten-search-index.sqlite"
    blobs_root = molten / "cloud-blobs"
    blobs = None
    meta = molten / "scm-metadata.sqlite"
    if meta.exists():
        try:
            con = sqlite3.connect(f"file:{meta}?mode=ro", uri=True)
            row = con.execute("SELECT value FROM meta WHERE key='account'").fetchone()
            con.close()
            if row and (blobs_root / row[0]).is_dir():
                blobs = blobs_root / row[0]
        except sqlite3.Error:
            blobs = None
    if blobs is None and blobs_root.is_dir():
        kids = [p for p in blobs_root.iterdir() if p.is_dir()]
        if kids:
            blobs = kids[0]
    return index, blobs


def _read_varint(data: bytes, i: int) -> tuple[int | None, int]:
    value = 0
    shift = 0
    while i < len(data):
        byte = data[i]
        i += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, i
        shift += 7
        if shift > 63:
            return None, i
    return None, i


def _iter_fields(data: bytes):
    i = 0
    while i < len(data):
        key, i = _read_varint(data, i)
        if key is None:
            break
        field = key >> 3
        wire = key & 7
        if wire == 0:
            value, i = _read_varint(data, i)
            yield field, wire, value
        elif wire == 1:
            i += 8
        elif wire == 5:
            i += 4
        elif wire == 2:
            length, i = _read_varint(data, i)
            if length is None or i + length > len(data):
                break
            yield field, wire, data[i : i + length]
            i += length
        else:
            break


def _blob_path(root: Path, digest: str) -> Path | None:
    if not digest or len(digest) < 4:
        return None
    path = root / digest[:2] / digest
    return path if path.is_file() else None


def _protobuf_message(data: bytes) -> bool:
    if not data:
        return False
    i = 0
    fields = 0
    delimited = 0
    while i < len(data):
        key, i = _read_varint(data, i)
        if key is None:
            return False
        field = key >> 3
        wire = key & 7
        if field == 0:
            return False
        if wire == 0:
            _value, i = _read_varint(data, i)
            if _value is None:
                return False
        elif wire == 1:
            i += 8
        elif wire == 5:
            i += 4
        elif wire == 2:
            length, i = _read_varint(data, i)
            if length is None or i + length > len(data):
                return False
            i += length
            delimited += 1
        else:
            return False
        if i > len(data):
            return False
        fields += 1
    return i == len(data) and fields > 0 and delimited > 0


def _clean_leaf(text: str) -> str:
    if any(ord(ch) < 32 and ch not in "\n\t\r" for ch in text):
        return ""
    return text.strip()


def _collect_strings(data: bytes, out: list[str], depth: int = 0) -> None:
    if depth > 8 or not data:
        return
    if _protobuf_message(data):
        for _field, wire, value in _iter_fields(data):
            if wire != 2 or not isinstance(value, (bytes, bytearray)):
                continue
            raw = bytes(value)
            if len(raw) == 32:
                continue
            _collect_strings(raw, out, depth + 1)
        return
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return
    cleaned = _clean_leaf(text)
    if cleaned:
        out.append(cleaned)


def _collect_hashes(data: bytes, out: list[str], depth: int = 0) -> None:
    if depth > 6 or not data:
        return
    for _field, wire, value in _iter_fields(data):
        if wire != 2 or not isinstance(value, (bytes, bytearray)):
            continue
        raw = bytes(value)
        if len(raw) == 32:
            digest = raw.hex()
            if digest not in out:
                out.append(digest)
            continue
        if len(raw) > 32 and len(raw) % 32 == 0 and len(raw) <= 256:
            for i in range(0, len(raw), 32):
                digest = raw[i : i + 32].hex()
                if digest not in out:
                    out.append(digest)
        if depth < 5:
            _collect_hashes(raw, out, depth + 1)


def _looks_like_protobuf(data: bytes) -> bool:
    fields = list(_iter_fields(data))
    return bool(fields)


def _field_text(data: bytes, want: int) -> str:
    for field, wire, value in _iter_fields(data):
        if field == want and wire == 2 and isinstance(value, (bytes, bytearray)):
            try:
                return bytes(value).decode("utf-8")
            except UnicodeDecodeError:
                return ""
    return ""


def _useful(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if stripped.startswith(SKIP_PREFIXES):
        return False
    if stripped.startswith("<"):
        return False
    if "call-" in stripped or "MST-" in stripped:
        return False
    if _HEX_RE.fullmatch(stripped):
        return False
    if stripped.startswith("{") and '"type"' in stripped[:48]:
        return False
    if any(ord(ch) < 32 and ch not in "\n\t\r" for ch in stripped):
        return False
    return True


def _user_facing(text: str) -> bool:
    if not _useful(text):
        return False
    return len(_CJK_RE.findall(text)) >= 2


def _display_user(text: str) -> bool:
    return _useful(text)


def _best_agent_text(strings: list[str]) -> str:
    cands = [s.strip() for s in strings if _user_facing(s)]
    return cands[-1] if cands else ""


def _best_text(strings: list[str], *, user_facing: bool) -> str:
    cands = [s.strip() for s in strings if (_user_facing(s) if user_facing else _useful(s))]
    if not cands:
        return ""
    return max(cands, key=len)


def _compact_id(session_id: str) -> str:
    compact = re.sub(r"[^A-Za-z0-9]", "", session_id)
    return compact[-31:] or "project"


def load_project_sessions(
    index_path: Path | None = None,
    blobs_root: Path | None = None,
    now: float | None = None,
    working_sec: int = 120,
    text_max: int = 511,
    title_max: int = 63,
    preview_max: int = 95,
    messages_per_session: int = 4,
) -> list[dict[str, Any]]:
    if index_path is None or blobs_root is None:
        default_index, default_blobs = default_project_paths()
        index_path = index_path or default_index
        blobs_root = blobs_root or default_blobs
    if index_path is None or blobs_root is None:
        return []
    if not Path(index_path).exists() or not Path(blobs_root).is_dir():
        return []

    sessions: list[dict[str, Any]] = []
    try:
        con = sqlite3.connect(f"file:{index_path}?mode=ro", uri=True)
        rows = con.execute(
            """
            SELECT id, session_id, title, updated_at, workspace
            FROM sessions
            WHERE project=1 AND side_chat=0
            ORDER BY updated_at DESC
            """
        ).fetchall()
        for pk, session_id, title, updated_at, workspace in rows:
            mtime = (updated_at / 1000.0) if updated_at > 10_000_000_000 else float(updated_at)
            messages: list[dict[str, str]] = []
            turns = con.execute(
                """
                SELECT turn, blob, user FROM turns
                WHERE session=?
                ORDER BY turn DESC
                LIMIT 8
                """,
                (pk,),
            ).fetchall()
            turns = list(reversed(turns))
            for _turn, blob, user_hash in turns:
                user_path = _blob_path(Path(blobs_root), user_hash)
                user_text = ""
                if user_path is not None:
                    user_raw = user_path.read_bytes()
                    user_text = _field_text(user_raw, 1).strip()
                    if not user_text:
                        strings: list[str] = []
                        _collect_strings(user_raw, strings)
                        user_text = _best_text(strings, user_facing=False)
                    if not _display_user(user_text):
                        user_text = ""
                    if user_text:
                        messages.append({"role": "user", "text": user_text[:text_max]})
                if not blob:
                    continue
                turn_path = _blob_path(Path(blobs_root), blob)
                if turn_path is None:
                    continue
                hashes: list[str] = []
                _collect_hashes(turn_path.read_bytes(), hashes)
                agent_text = ""
                for digest in hashes:
                    if digest == user_hash:
                        continue
                    path = _blob_path(Path(blobs_root), digest)
                    if path is None:
                        continue
                    strings = []
                    _collect_strings(path.read_bytes(), strings)
                    cand = _best_agent_text(strings)
                    if cand:
                        agent_text = cand
                if agent_text and (user_text or not messages or messages[-1]["role"] != "agent"):
                    messages.append({"role": "agent", "text": agent_text[:text_max]})
                elif agent_text and not user_text:
                    # Keep the assistant line even when the user turn was a system wrapper.
                    if not messages or messages[-1].get("text") != agent_text:
                        messages.append({"role": "agent", "text": agent_text[:text_max]})
            if not messages:
                continue
            preview = ""
            for msg in reversed(messages):
                if msg["role"] != "tool":
                    preview = msg["text"]
                    break
            status = "idle"
            if now is not None and now - mtime <= working_sec:
                status = "working"
            title_text = (title or workspace or "Project")[:title_max]
            sessions.append(
                {
                    "id": _compact_id(str(session_id)),
                    "title": title_text,
                    "status": status,
                    "updated_at": int(mtime),
                    "preview": preview[:preview_max],
                    "messages": messages[-messages_per_session:],
                    "_mtime": mtime,
                }
            )
        con.close()
    except sqlite3.Error:
        return []
    return sessions
