#!/usr/bin/env python3
"""Non-destructively install Cursor hooks that forward events to the AgentPet bridge."""
from __future__ import annotations

import json
import os
import sys
import tempfile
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
    except json.JSONDecodeError as exc:
        print(f"[install] error: cannot parse {path}: {exc}", file=sys.stderr)
        print(
            "[install] Fix or backup the file, then run this installer again "
            "(refusing to overwrite invalid JSON).",
            file=sys.stderr,
        )
        sys.exit(1)


def write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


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

    write_json_atomic(hooks_path, cfg)
    print(f"[install] hook script: {HOOK_SCRIPT}")
    print(f"[install] wrote {hooks_path}")
    print("[install] done. Restart Cursor or check the Hooks panel to approve commands.")
    return 0


if __name__ == "__main__":
    sys.exit(main())