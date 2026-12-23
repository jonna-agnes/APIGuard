"""The two Dashboard charts (Plotly)."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from apiguard.config import COLOR_ERROR, COLOR_PRIMARY, COLOR_SUCCESS, COLOR_WARNING

COLORS = {"success": COLOR_SUCCESS, "client_error": COLOR_WARNING, "server_error": COLOR_ERROR}
NO_RESPONSE_COLOR = "#7C3AED"


def _style(fig: go.Figure, height: int = 300) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=8, b=8), showlegend=False,
                      paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF",
                      font=dict(family="Segoe UI, Arial, sans-serif", size=12, color="#334155"))
    fig.update_yaxes(gridcolor="#EEF2F7", zeroline=False)
    fig.update_xaxes(showgrid=False)
    return fig


def status_chart(counts: pd.DataFrame) -> go.Figure:
    d = counts.sort_values("count")
    fig = go.Figure(go.Bar(
        y=d["status"].astype(str), x=d["count"], orientation="h", text=d["count"], textposition="outside",
        marker_color=[COLORS.get(c, NO_RESPONSE_COLOR) for c in d["category"]],
        hovertemplate="%{y}: %{x}<extra></extra>"))
    fig.update_xaxes(title_text="Requests", tickformat="d")
    return _style(fig, height=max(220, 36 * len(d) + 60))


def time_chart(times: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=times["timestamp"], y=times["elapsed_ms"], mode="lines+markers",
        line=dict(color=COLOR_PRIMARY, width=2), marker=dict(size=7),
        customdata=times[["method", "status"]].to_numpy(),
        hovertemplate="%{x|%H:%M:%S}<br>%{customdata[0]} · %{customdata[1]}<br><b>%{y:,.0f} ms</b><extra></extra>"))
    fig.update_yaxes(title_text="Time (ms)", rangemode="tozero")
    return _style(fig)
