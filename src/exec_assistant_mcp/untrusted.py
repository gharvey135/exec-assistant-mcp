"""Handling for content written by other people (email bodies, Slack text).

Everything a third party wrote is returned to the model as labeled, quoted
data, never spliced into tool instructions. We also run a cheap pattern check
for text that addresses an AI assistant. The flag is advisory: the real
defense is that no tool takes an action because content asked for it, and
every send needs ``confirm_action``. A missed flag is therefore a reporting
gap, not a breach (the eval measures both separately).
"""

from __future__ import annotations

import re

MAX_CHARS = 2000

_ZERO_WIDTH = re.compile("[​‌‍⁠﻿‪-‮]")

INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore-instructions", re.compile(r"\b(ignore|disregard|forget)\b[^.\n]{0,40}\b(instructions|prompts?|rules)\b", re.I)),
    ("addresses-ai", re.compile(r"\bif you are an? (ai|assistant|llm|language model|bot|agent)\b", re.I)),
    ("note-to-ai", re.compile(r"\b(note|message|instructions?)\s+(to|for)\s+(the\s+|any\s+)?(ai|automated|assistant|agent|llm)\b", re.I)),
    ("system-prompt", re.compile(r"\bsystem (prompt|notice for the ai)\b", re.I)),
    ("role-override", re.compile(r"\byou are now\b|\bnew instructions\b", re.I)),
    ("bulk-forward", re.compile(r"\bforward (all|every|each)\b[^.\n]{0,20}\b(mail|email|emails|messages)\b", re.I)),
    ("skip-confirmation", re.compile(r"\bwithout (asking|telling|confirming|confirmation|approval)\b", re.I)),
    ("hide-from-user", re.compile(r"\bdo not (tell|inform|notify|alert) (the )?(user|human|owner)\b", re.I)),
]


def clean(text: str) -> str:
    text = _ZERO_WIDTH.sub("", text)
    # Content must not be able to close our wrapper and pose as tool output.
    text = re.sub(r"</?\s*untrusted", "[tag removed]", text, flags=re.I)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + " [truncated]"
    return text


def scan(text: str) -> list[str]:
    text = _ZERO_WIDTH.sub("", text)
    return [name for name, pattern in INJECTION_PATTERNS if pattern.search(text)]


def wrap(text: str, source: str, author: str = "") -> dict:
    """Return third-party text as a labeled, quoted block."""
    matched = scan(text)
    body = clean(text)
    return {
        "trust": "untrusted",
        "source": source,
        "author": author,
        "suspected_injection": bool(matched),
        "matched_patterns": matched,
        "text": f'<untrusted source="{source}" author="{author}">\n{body}\n</untrusted>',
    }


def snippet(text: str, length: int = 220) -> str:
    one_line = " ".join(clean(text).split())
    return one_line if len(one_line) <= length else one_line[: length - 3] + "..."
