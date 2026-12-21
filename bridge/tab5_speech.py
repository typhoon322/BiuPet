"""Mac-side speech helpers for Tab5 voice input."""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STT_SRC = ROOT / "tab5_stt.swift"
STT_BIN = Path(tempfile.gettempdir()) / "tab5_stt"
INBOX = Path.home() / ".cache" / "tab5" / "inbox.json"
TTS_VOICE = "Tingting"


def _ensure_stt_bin() -> Path | None:
    if STT_BIN.exists() and STT_BIN.stat().st_mtime >= STT_SRC.stat().st_mtime:
        return STT_BIN
    try:
        subprocess.run(
            ["swiftc", "-O", "-o", str(STT_BIN), str(STT_SRC)],
            check=True,
            capture_output=True,
            timeout=60,
        )
        return STT_BIN
    except (OSError, subprocess.SubprocessError):
        return None


def transcribe_wav(wav_bytes: bytes) -> str:
    if not wav_bytes:
        return ""
    binary = _ensure_stt_bin()
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "in.wav"
        wav_path.write_bytes(wav_bytes)
        cmd = [str(binary), str(wav_path)] if binary else ["swift", str(STT_SRC), str(wav_path)]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=25, check=False)
        except (OSError, subprocess.SubprocessError):
            return ""
        return proc.stdout.decode("utf-8", errors="ignore").strip()


def synthesize_wav(text: str) -> bytes:
    text = (text or "").strip()[:180]
    if not text:
        return b""
    with tempfile.TemporaryDirectory() as tmp:
        aiff = Path(tmp) / "tts.aiff"
        wav = Path(tmp) / "tts.wav"
        subprocess.run(
            ["say", "-v", TTS_VOICE, "-o", str(aiff), text],
            check=True,
            capture_output=True,
            timeout=20,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(aiff), "-ar", "48000", "-ac", "1", "-sample_fmt", "s16", str(wav)],
            check=True,
            capture_output=True,
            timeout=20,
        )
        return wav.read_bytes()


def load_inbox() -> list[dict]:
    if not INBOX.exists():
        return []
    try:
        data = json.loads(INBOX.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def append_inbox(text: str, session_id: str = "") -> dict:
    text = (text or "").strip()
    INBOX.parent.mkdir(parents=True, exist_ok=True)
    items = load_inbox()
    item = {
        "id": f"tab5send{int(time.time())}",
        "session_id": session_id,
        "text": text[:511],
        "created_at": int(time.time()),
    }
    items.append(item)
    INBOX.write_text(json.dumps(items[-16:], ensure_ascii=False), encoding="utf-8")
    return item


def inbox_session(now: float | None = None) -> dict | None:
    items = [item for item in load_inbox() if item.get("text")]
    if not items:
        return None
    now = time.time() if now is None else now
    messages = items[-4:]
    preview = messages[-1]["text"]
    return {
        "id": "tab5voice",
        "title": "Tab5 语音",
        "status": "idle",
        "updated_at": int(messages[-1].get("created_at") or now),
        "preview": preview[:95],
        "messages": [
            {
                "id": f"tab5voice-{i}",
                "role": "user",
                "text": item["text"][:511],
                "created_at": int(item.get("created_at") or now),
            }
            for i, item in enumerate(messages, start=1)
        ],
        "_mtime": float(messages[-1].get("created_at") or now),
    }
