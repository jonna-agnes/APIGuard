"""Turns request history into a table and a few simple numbers for the Dashboard."""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from apiguard.models import RequestResult


def to_dataframe(records: list[RequestResult]) -> pd.DataFrame:
    rows = [{
        "id": r.id,
        "timestamp": r.timestamp,
        "method": r.method,
        "url": r.url,
        "status_code": r.status_code,
        "status": r.status_label,
        "elapsed_ms": r.elapsed_ms,
        "success": r.success,
        "category": r.category,
    } for r in records]
    df = pd.DataFrame(rows, columns=["id", "timestamp", "method", "url", "status_code", "status",
                                     "elapsed_ms", "success", "category"])
    if not df.empty:
        ts = pd.to_datetime(df["timestamp"], utc=True, format="ISO8601")
        df["timestamp"] = ts.dt.tz_convert(datetime.now().astimezone().tzinfo).dt.tz_localize(None)
    df["status_code"] = df["status_code"].astype("Int64")  # network errors have no status code
    return df


def summary(df: pd.DataFrame) -> dict[str, float | int | None]:
    """Total requests, success rate and average time.
    Average time only counts requests that got an answer (a timeout isn't the server's speed)."""
    total = len(df)
    if total == 0:
        return {"total": 0, "success_rate": None, "avg_ms": None}
    answered = df.loc[df["status_code"].notna(), "elapsed_ms"]
    return {
        "total": total,
        "success_rate": df["success"].sum() / total * 100,
        "avg_ms": float(answered.mean()) if len(answered) else None,
    }


def status_counts(df: pd.DataFrame) -> pd.DataFrame:
    """How many times each status (or error) happened."""
    out = df.groupby(["status", "category"]).size().reset_index(name="count")
    return out.sort_values("count", ascending=False)


def response_times(df: pd.DataFrame) -> pd.DataFrame:
    """Time taken by each request that got an answer, oldest first."""
    return df[df["status_code"].notna()].sort_values("timestamp")
