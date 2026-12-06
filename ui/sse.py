"""Minimal Server-Sent-Events line parser (no app imports)."""
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator


def parse_sse_lines(lines: Iterable[str]) -> Iterator[dict]:
    for line in lines:
        if line.startswith("data: "):
            yield json.loads(line[len("data: "):])
