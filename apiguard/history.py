"""Request history: an in-memory list (lives in Streamlit session state) with optional
JSON-file persistence. Records are RequestResult objects that were already masked by
http_client, so no raw secrets ever reach this module or the file on disk.
"""
from __future__ import annotations

import json
from pathlib import Path

from apiguard.config import MAX_BODY_CHARS_STORED, MAX_HISTORY_RECORDS, history_file
from apiguard.models import RequestResult


class HistoryStore:
    def __init__(self, path: Path | None = None, persist: bool = True) -> None:
        self.path = path or history_file()
        self.persist = persist
        self.records: list[RequestResult] = []
        self.load_error: str = ""

    # ---- persistence ---------------------------------------------------------
    def load(self) -> None:
        """Load saved history if the file exists. A corrupt file is reported, not fatal."""
        if not self.path or not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.records = [RequestResult.from_dict(d) for d in raw][-MAX_HISTORY_RECORDS:]
        except (OSError, ValueError, TypeError) as exc:
            self.load_error = f"Could not read {self.path.name}: {exc}. Starting with empty history."
            self.records = []

    def save(self) -> None:
        if not (self.persist and self.path):
            return
        data = []
        for r in self.records:
            d = r.to_dict()
            if len(d["body_text"]) > MAX_BODY_CHARS_STORED:  # keep the file small
                d["body_text"] = d["body_text"][:MAX_BODY_CHARS_STORED]
                d["body_truncated"] = True
            data.append(d)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)  # atomic swap: never leaves a half-written file

    # ---- operations ----------------------------------------------------------
    def add(self, result: RequestResult) -> None:
        self.records.append(result)
        if len(self.records) > MAX_HISTORY_RECORDS:
            self.records = self.records[-MAX_HISTORY_RECORDS:]
        self.save()

    def get(self, record_id: str) -> RequestResult | None:
        return next((r for r in self.records if r.id == record_id), None)

    def clear(self) -> None:
        self.records = []
        if self.path and self.path.exists():
            self.path.unlink()

    def __len__(self) -> int:
        return len(self.records)

