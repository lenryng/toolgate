"""Token usage + cost helpers for Toolgate events.

Usage comes from two places:
* the Claude Code PreToolUse payload carries ``transcript_path``; the last assistant
  ``message.usage`` entry is the cost of the turn that asked for this tool call;
* explicit ``--tokens-in/--tokens-out`` on ``toolgate check``.

Cost is an estimate: input tokens (including cache tokens) at TOOLGATE_USD_PER_MTOK_INPUT
(default $3 / 1M) and output tokens at TOOLGATE_USD_PER_MTOK_OUTPUT (default $15 / 1M).
Override the rates through the environment to match your model.
"""
from __future__ import annotations

import json
import os


def _rate(name: str, default: str) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return float(default)


USD_PER_MTOK_INPUT = _rate("TOOLGATE_USD_PER_MTOK_INPUT", "3.0")
USD_PER_MTOK_OUTPUT = _rate("TOOLGATE_USD_PER_MTOK_OUTPUT", "15.0")


def estimate_cost(input_tokens: int = 0, output_tokens: int = 0) -> float:
    return round(
        input_tokens / 1_000_000 * USD_PER_MTOK_INPUT
        + output_tokens / 1_000_000 * USD_PER_MTOK_OUTPUT,
        6,
    )


def make_usage(input_tokens: int = 0, output_tokens: int = 0, source: str = "explicit") -> dict:
    inp = int(input_tokens or 0)
    out = int(output_tokens or 0)
    return {
        "input_tokens": inp,
        "output_tokens": out,
        "cost_usd": estimate_cost(inp, out),
        "source": source,
    }


def usage_from_transcript(path: str | None, tail_bytes: int = 262144) -> dict | None:
    """Read the last assistant ``message.usage`` entry from a Claude Code transcript JSONL."""
    if not path or not os.path.isfile(path):
        return None
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            if size > tail_bytes:
                fh.seek(size - tail_bytes)
                fh.readline()  # drop the partial first line
            raw = fh.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    usage = None
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict):
            continue
        message = entry.get("message")
        block = message.get("usage") if isinstance(message, dict) else None
        if isinstance(block, dict) and ("input_tokens" in block or "output_tokens" in block):
            inp = (
                int(block.get("input_tokens") or 0)
                + int(block.get("cache_creation_input_tokens") or 0)
                + int(block.get("cache_read_input_tokens") or 0)
            )
            out = int(block.get("output_tokens") or 0)
            usage = make_usage(inp, out, source="transcript")
    return usage
