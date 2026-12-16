#!/usr/bin/env python3
"""Non-destructively install Cursor hooks that forward events to the AgentPet bridge."""
from __future__ import annotations

import json
import sys
from pathlib import Path

HOOK_SCRIPT = str(Path(__file__).resolve().parent / "cursor_hook.sh")

EVENTS = [
    "sessionStart",
    "beforeSubmitPrompt",
    "preToolUse",
    "postToolUse",
    "postToolUseFailure",
    "stop",
    "afterAgentResponse",
]


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def is_agentpet_entry(entry: dict) -> bool:
    cmd = entry.get("command", "")
    return "cursor_hook.sh" in cmd


def hook_command(event: str) -> dict:
    return {
        "command": f'AGENTPET_HOOK_EVENT={event} "{HOOK_SCRIPT}"',
    }


def main() -> int:
    cursor_dir = Path.home() / ".cursor"
    hooks_path = cursor_dir / "hooks.json"

    cfg = load_json(hooks_path)
    cfg["version"] = 1
    hooks = cfg.setdefault("hooks", {})

    for event in EVENTS:
        entries = hooks.get(event, [])
        entries = [e for e in entries if not is_agentpet_entry(e)]
        entries.append(hook_command(event))
        hooks[event] = entries

    cursor_dir.mkdir(parents=True, exist_ok=True)
    hooks_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    print(f"[install] hook script: {HOOK_SCRIPT}")
    print(f"[install] wrote {hooks_path}")
    print("[install] done. Restart Cursor or check the Hooks panel to approve commands.")
    return 0


if __name__ == "__main__":
    sys.exit(main())