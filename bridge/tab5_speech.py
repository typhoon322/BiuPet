"""Mac-side speech helpers for Tab5 voice input."""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STT_SRC = ROOT / "tab5_stt.swift"
STT_APP = Path.home() / "Library" / "Caches" / "tab5" / "Tab5STT.app"
STT_BIN = STT_APP / "Contents" / "MacOS" / "Tab5STT"
STT_PLIST = STT_APP / "Contents" / "Info.plist"
INBOX = Path.home() / ".cache" / "tab5" / "inbox.json"
TTS_VOICE = "Tingting"

_STT_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>zh_CN</string>
  <key>CFBundleExecutable</key>
  <string>Tab5STT</string>
  <key>CFBundleIdentifier</key>
  <string>local.tab5.stt</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>Tab5STT</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSUIElement</key>
  <false/>
  <key>NSSpeechRecognitionUsageDescription</key>
  <string>Tab5 语音输入需要把录音转成文字。</string>
</dict>
</plist>
"""


def stt_helper_path() -> Path | None:
    return _ensure_stt_bin()


def _ensure_stt_bin() -> Path | None:
    STT_BIN.parent.mkdir(parents=True, exist_ok=True)
    plist_text = STT_PLIST.read_text(encoding="utf-8") if STT_PLIST.exists() else ""
    plist_stale = (
        "NSSpeechRecognitionUsageDescription" not in plist_text
        or "<key>LSUIElement</key>\n  <false/>" not in plist_text
    )
    binary_stale = (not STT_BIN.exists()) or STT_BIN.stat().st_mtime < STT_SRC.stat().st_mtime
    if plist_stale:
        STT_PLIST.write_text(_STT_PLIST, encoding="utf-8")
    if binary_stale or plist_stale:
        try:
            subprocess.run(
                [
                    "swiftc",
                    "-O",
                    "-o",
                    str(STT_BIN),
                    str(STT_SRC),
                    "-framework",
                    "AppKit",
                    "-framework",
                    "Speech",
                    "-Xlinker",
                    "-sectcreate",
                    "-Xlinker",
                    "__TEXT",
                    "-Xlinker",
                    "__info_plist",
                    "-Xlinker",
                    str(STT_PLIST),
                ],
                check=True,
                capture_output=True,
                timeout=60,
            )
        except (OSError, subprocess.SubprocessError):
            return None
    if binary_stale or plist_stale:
        try:
            subprocess.run(
                ["codesign", "--force", "--deep", "--sign", "-", str(STT_APP)],
                check=True,
                capture_output=True,
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError):
            return None
    return STT_BIN if STT_BIN.exists() else None


def transcribe_wav(wav_bytes: bytes) -> str:
    if not wav_bytes:
        return ""
    binary = _ensure_stt_bin()
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "in.wav"
        out_path = Path(tmp) / "out.txt"
        status_path = Path(tmp) / "status.txt"
        wav_path.write_bytes(wav_bytes)
        if binary is None:
            return ""
        try:
            subprocess.run(
                [
                    "open",
                    "-W",
                    "-n",
                    "-a",
                    str(STT_APP),
                    "--args",
                    str(wav_path),
                    str(out_path),
                    str(status_path),
                ],
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return ""
        if status_path.exists():
            print("[tab5-stt] %s" % status_path.read_text(encoding="utf-8").strip(), flush=True)
        if not out_path.exists():
            return ""
        return out_path.read_text(encoding="utf-8").strip()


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
