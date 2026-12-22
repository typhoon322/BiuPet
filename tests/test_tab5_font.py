"""Tab5 UI font must cover live conversation text and status labels."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))

from tab5_snapshot import build_snapshot  # noqa: E402

FONT_C = ROOT / "firmware-tab5" / "main" / "font_cjk_18.c"
UI_STRINGS = [
    "AgentPet",
    "本地样板",
    "暂无会话",
    "工作中",
    "完成",
    "空闲",
    "说话",
    "发送",
    "点说话开始",
    "正在听…",
    "没听清，请再试",
    "Tab5 语音",
    "显示初始化失败",
    "已连接",
    "等待 Mac",
    "正在连接",
    "等待 Wi-Fi",
    "电池",
    "蓝牙关",
    "Wi-Fi 未连接",
    "Wi-Fi 已连接",
    "(无标题)",
    "(空消息)",
]


def font_codepoints(path: Path) -> set[int]:
    text = path.read_text(encoding="utf-8")
    cps = set(range(32, 127))
    lists = re.findall(
        r"static const uint16_t unicode_list_\d+\[\] = \{([^}]+)\}",
        text,
        flags=re.S,
    )
    starts = [int(x) for x in re.findall(r"\.range_start = (\d+), \.range_length = \d+, \.glyph_id_start = \d+,\s*\.unicode_list = unicode_list_", text)]
    if lists and not starts:
        starts = [183] * len(lists)
    for start, body in zip(starts, lists):
        for raw in re.findall(r"0x[0-9a-fA-F]+|\d+", body):
            cps.add(start + int(raw, 0))
    # also accept explicit symbols comment if present
    m = re.search(r"--symbols\s+(.*?)\s+-o ", text)
    if m:
        cps.update(ord(ch) for ch in m.group(1))
    return cps


def missing_chars(text: str, cps: set[int]) -> str:
    out = []
    for ch in text:
        if ch in "\n\r\t":
            continue
        if ord(ch) not in cps and ch not in out:
            out.append(ch)
    return "".join(out)


def test_status_labels_are_in_font():
    cps = font_codepoints(FONT_C)
    assert missing_chars("已连接", cps) == ""
    assert missing_chars("等待 Mac", cps) == ""
    for label in UI_STRINGS:
        assert missing_chars(label, cps) == "", label


def test_live_snapshot_text_is_in_font():
    cps = font_codepoints(FONT_C)
    snap = build_snapshot()
    blobs = [snap.get("status", "")]
    for session in snap["sessions"]:
        blobs.extend([session.get("title", ""), session.get("preview", "")])
        for msg in session.get("messages", []):
            blobs.append(msg.get("text", ""))
    missing = missing_chars("".join(blobs), cps)
    assert missing == "", f"missing {len(missing)} glyphs: {missing[:80]}"
