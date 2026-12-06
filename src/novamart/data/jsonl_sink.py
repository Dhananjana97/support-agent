"""EventSink implementation: append one JSON object per line to a file."""
from __future__ import annotations

import json
from pathlib import Path


class JsonlFileSink:
    def __init__(self, path: Path) -> None:
        self.path = path

    def record(self, entry: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
