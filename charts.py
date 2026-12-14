"""Plotly chart builders. Every chart uses large fonts, direct value labels and very little chrome,
so it stays readable when projected in a meeting room."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from analytics import choose_unit

INK, MUTED, GRID = "#16202E", "#5B6B7F", "#E6EBF1"
PRIMARY, SOFT = "#0E7C86", "#BFE0E3"
RED, AMBER, GREEN = "#D9483B", "#C98A00", "#1E8E5A"
FONT = "Inter, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
STATUS_COLORS = {"Delivered": "#0E7C86", "Shipped": "#6BBDC4", "Pending": "#E3B341",
                 "Cancelled": "#D9483B", "Returned": "#8A94A6"}


def _base(fig: go.Figure, height: int = 360, legend: bool = False) -> go.Figure:
    fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=4, r=12, t=8, b=4),
        font=dict(family=FONT, size=14, color=INK), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        showlegend=legend, bargap=0.35,
        hoverlabel=dict(font=dict(family=FONT, size=14), bgcolor="white", bordercolor=GRID),
    )
    fig.update_xaxes(showline=False, zeroline=False, tickfont=dict(size=13, color=MUTED))
    fig.update_yaxes(zeroline=False, tickfont=dict(size=13, color=MUTED))
    return fig


def _money_label(v: float, symbol: str, suf: str, div: float) -> str:
    return f"{symbol}{v / div:,.1f}{suf}" if div > 1 else f"{symbol}{v:,.0f}"


def trend_bar(t: pd.DataFrame, freq: str, symbol: str, style: str) -> go.Figure:
    div, suf = choose_unit(float(t["revenue"].max()) if len(t) else 0, style)
    hover_x = {"D": "%a %d %b %Y", "W": "Week of %d %b %Y", "M": "%B %Y"}[freq]
    tick_fmt = {"D": "%d %b", "W": "%d %b", "M": "%b %Y"}[freq]
    fig = go.Figure(go.Bar(
        x=t["period"], y=t["revenue"] / div, marker_color=PRIMARY,
        text=[_money_label(v, symbol, suf, div) for v in t["revenue"]] if len(t) <= 14 else None,
        textposition="outside", textfont=dict(size=14, color=INK), cliponaxis=False,
        customdata=np.c_[t["revenue"], t["orders"]],
        hovertemplate=f"<b>%{{x|{hover_x}}}</b><br>Net revenue: {symbol}%{{customdata[0]:,.0f}}"
                      "<br>Orders: %{customdata[1]:,}<extra></extra>",
    ))
    _base(fig, 380)
    fig.update_yaxes(tickprefix=symbol, ticksuffix=suf, tickformat=",.4~g", gridcolor=GRID)
    fig.update_xaxes(tickformat=tick_fmt, tickvals=t["period"] if len(t) <= 14 else None)
    return fig


def hbar(labels, values, text, color: str = PRIMARY, height: int | None = None, colors=None) -> go.Figure:
    """Horizontal bars, largest on top, with the value printed at the end of each bar."""
    labels, values = list(labels), list(values)
    fig = go.Figure(go.Bar(
        y=labels, x=values, orientation="h", marker_color=colors or color, text=list(text),
        textposition="outside", textfont=dict(size=14, color=INK), cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>%{text}<extra></extra>",
    ))
    _base(fig, height or max(260, 46 * len(labels) + 40))
    fig.update_yaxes(autorange="reversed", automargin=True, tickfont=dict(size=14, color=INK))
    fig.update_xaxes(visible=False, range=[0, (max(values) if values else 1) * 1.25 or 1])
    return fig


def donut(status: pd.DataFrame) -> go.Figure:
    fig = go.Figure(go.Pie(
        labels=status["status"].astype(str), values=status["orders"], hole=0.62, sort=False,
        marker=dict(colors=[STATUS_COLORS.get(s, "#999") for s in status["status"].astype(str)],
                    line=dict(color="white", width=2)),
        textinfo="percent", textfont=dict(size=14, color="white"), insidetextorientation="horizontal",
        hovertemplate="<b>%{label}</b><br>%{value:,} orders (%{percent})<extra></extra>",
    ))
    _base(fig, 360, legend=True)
    fig.update_layout(legend=dict(font=dict(size=14), orientation="v", y=0.5, x=1.0),
                      annotations=[dict(text=f"<b>{int(status['orders'].sum()):,}</b><br>orders", showarrow=False,
                                        font=dict(size=20, color=INK), x=0.5, y=0.5, xref="paper", yref="paper")])
    return fig


def rate_line(t: pd.DataFrame, avg: float, freq: str) -> go.Figure:
    hover_x = {"D": "%a %d %b", "W": "Week of %d %b", "M": "%B %Y"}[freq]
    fig = go.Figure(go.Scatter(
        x=t["period"], y=t["rate"], mode="lines+markers", line=dict(color=RED, width=3),
        marker=dict(size=8), customdata=np.c_[t["cancelled"], t["placed"]],
        hovertemplate=f"<b>%{{x|{hover_x}}}</b><br>Cancellation rate: %{{y:.1%}}"
                      "<br>%{customdata[0]:,} of %{customdata[1]:,} orders<extra></extra>",
    ))
    fig.add_hline(y=avg, line=dict(color=MUTED, dash="dash", width=1.5),
                  annotation_text=f"Average {avg:.1%}", annotation_position="top left",
                  annotation_font=dict(size=13, color=MUTED))
    _base(fig, 340)
    top = max(float(t["rate"].max(skipna=True)) if len(t) else 0.1, avg) * 1.25
    fig.update_yaxes(tickformat=".0%", gridcolor=GRID, range=[0, max(top, 0.05)])
    fig.update_xaxes(tickformat={"D": "%d %b", "W": "%d %b", "M": "%b %Y"}[freq])
    return fig


def count_columns(labels, values) -> go.Figure:
    fig = go.Figure(go.Bar(x=list(labels), y=list(values), marker_color=PRIMARY, text=[f"{v:,}" for v in values],
                           textposition="outside", textfont=dict(size=14, color=INK), cliponaxis=False,
                           hovertemplate="<b>%{x}</b><br>%{y:,} customers<extra></extra>"))
    _base(fig, 340)
    fig.update_yaxes(visible=False, range=[0, (max(values) if len(values) else 1) * 1.2])
    fig.update_xaxes(tickfont=dict(size=14, color=INK))
    return fig
