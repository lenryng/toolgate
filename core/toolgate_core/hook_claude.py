"""Install / remove the Toolgate PreToolUse hook in Claude Code settings.

The hook entry lives in `<scope>/.claude/settings.json` (`scope="project"`, the default) or
`~/.claude/settings.json` (`scope="user"`). Installation is idempotent: an existing Toolgate
entry is updated in place, other settings and other hooks are preserved, and a timestamped
backup of any existing file is written before the first modification.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import time

MATCHER = "Bash|Read|Write|Edit|MultiEdit|NotebookEdit|Grep|Glob"
MARKER = "claude_code_hook.py"


def adapter_path() -> str:
    """Absolute path to adapters/claude_code_hook.py next to the package."""
    here = os.path.dirname(os.path.abspath(__file__))  # .../core/toolgate_core
    root = os.path.dirname(os.path.dirname(here))  # repo root
    return os.path.join(root, "adapters", "claude_code_hook.py")


def settings_path(scope: str = "project", claude_dir: str | None = None) -> str:
    if claude_dir:
        return os.path.join(os.path.expanduser(claude_dir), "settings.json")
    if scope == "user":
        return os.path.expanduser("~/.claude/settings.json")
    return os.path.join(os.getcwd(), ".claude", "settings.json")


def token_path(state_dir: str | None = None) -> str:
    base = os.path.expanduser(state_dir) if state_dir else os.path.expanduser("~/.toolgate")
    return os.path.join(base, "token")


def write_token_file(token: str, state_dir: str | None = None) -> str:
    """Store the workspace API token in <state_dir>/token with 0600 permissions; return its path."""
    path = token_path(state_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(token.strip() + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def hook_command(policy_path: str = "toolgate.policy.yaml", state_dir: str | None = None,
                 server: str | None = None, from_server: bool = False) -> str:
    """Command Claude Code runs for each PreToolUse event (policy from file, or pulled from a server)."""
    base = os.path.expanduser(state_dir) if state_dir else os.path.expanduser("~/.toolgate")
    parts = ["python3", shlex.quote(adapter_path()), "--state-dir", shlex.quote(base)]
    if from_server:
        parts += ["--server", shlex.quote(server or "http://127.0.0.1:8787"), "--from-server"]
    else:
        parts += ["--file", shlex.quote(os.path.abspath(os.path.expanduser(policy_path)))]
    return " ".join(parts)


def _load(path: str) -> dict:
    if not os.path.isfile(path):
        return {}
    with open(path, "r", encoding="utf-8") as fh:
        raw = fh.read().strip()
    if not raw:
        return {}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("settings.json must contain a JSON object")
    return data


def _save(path: str, data: dict, backup: bool = True) -> str | None:
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    backup_path = None
    if backup and os.path.isfile(path):
        backup_path = path + ".bak-" + time.strftime("%Y%m%d-%H%M%S")
        if os.path.exists(backup_path):
            backup_path = path + ".bak-" + time.strftime("%Y%m%d-%H%M%S") + "-" + str(os.getpid())
        shutil.copy2(path, backup_path)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)
    return backup_path


def _groups(data: dict) -> list:
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError("'hooks' in settings.json must be an object")
    groups = hooks.setdefault("PreToolUse", [])
    if not isinstance(groups, list):
        raise ValueError("'hooks.PreToolUse' in settings.json must be a list")
    return groups


def _is_ours(entry) -> bool:
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("command"), str)
        and MARKER in entry["command"]
    )


def install(scope: str = "project", policy_path: str = "toolgate.policy.yaml",
            claude_dir: str | None = None, server: str | None = None,
            from_server: bool = False, token: str | None = None,
            state_dir: str | None = None) -> dict:
    path = settings_path(scope, claude_dir)
    data = _load(path)
    groups = _groups(data)
    command = hook_command(policy_path, state_dir=state_dir, server=server, from_server=from_server)
    updated = False
    for group in groups:
        if not isinstance(group, dict):
            continue
        inner = group.get("hooks")
        if not isinstance(inner, list):
            continue
        for entry in inner:
            if _is_ours(entry):
                entry["command"] = command
                updated = True
    if not updated:
        groups.append({"matcher": MATCHER, "hooks": [{"type": "command", "command": command}]})
    backup_path = _save(path, data)
    token_file = None
    if from_server and token:
        token_file = write_token_file(token, state_dir)
    return {"path": path, "command": command, "updated": updated, "backup": backup_path,
            "token_file": token_file}


def uninstall(scope: str = "project", claude_dir: str | None = None) -> dict:
    path = settings_path(scope, claude_dir)
    if not os.path.isfile(path):
        return {"path": path, "removed": 0, "existed": False, "backup": None}
    data = _load(path)
    removed = 0
    hooks = data.get("hooks")
    if isinstance(hooks, dict) and isinstance(hooks.get("PreToolUse"), list):
        new_groups = []
        for group in hooks["PreToolUse"]:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                keep = [entry for entry in group["hooks"] if not _is_ours(entry)]
                removed += len(group["hooks"]) - len(keep)
                if keep:
                    new_groups.append({**group, "hooks": keep})
            else:
                new_groups.append(group)
        hooks["PreToolUse"] = new_groups
        if not new_groups:
            hooks.pop("PreToolUse", None)
    backup_path = _save(path, data) if removed else None
    return {"path": path, "removed": removed, "existed": True, "backup": backup_path}


def status(scope: str = "project", claude_dir: str | None = None) -> dict:
    path = settings_path(scope, claude_dir)
    installed = False
    command = None
    try:
        data = _load(path)
        hooks = data.get("hooks")
        if isinstance(hooks, dict) and isinstance(hooks.get("PreToolUse"), list):
            for group in hooks["PreToolUse"]:
                if isinstance(group, dict) and isinstance(group.get("hooks"), list):
                    for entry in group["hooks"]:
                        if _is_ours(entry):
                            installed = True
                            command = entry.get("command")
    except (OSError, ValueError):
        pass
    return {"path": path, "installed": installed, "command": command}
