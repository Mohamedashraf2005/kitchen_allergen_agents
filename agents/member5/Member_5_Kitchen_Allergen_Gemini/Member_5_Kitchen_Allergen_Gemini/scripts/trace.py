"""Small JSONL event logger. Caller must pass only controlled metadata."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import json


class TraceRecorder:
    def __init__(self, path: Path, case_id: str):
        self.path = path
        self.case_id = case_id
        self.sequence = 0
        path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, stage: str, status: str, **metadata):
        self.sequence += 1
        entry = {"case_id": self.case_id, "sequence": self.sequence,
                 "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                 "stage": stage, "status": status, **metadata}
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n")
        return entry
