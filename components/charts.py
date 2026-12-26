"""Plotly charts."""
from __future__ import annotations

import plotly.express as px
import plotly.graph_objects as go

PALETTE = ["#0B1F3A", "#14B8A6", "#2DD4BF", "#0F4C75", "#5EEAD4", "#64748B", "#F59E0B"]


def _style(fig, height=340):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="DM Sans, Segoe UI, sans-serif", color="#24364d", size=12), title_font=dict(color="#142943", size=15), legend=dict(orientation="h", y=-0.15, font=dict(color="#34465b")), xaxis=dict(tickfont=dict(color="#34465b"), gridcolor="#e8e1d7", zerolinecolor="#d8d0c4"), yaxis=dict(tickfont=dict(color="#34465b"), gridcolor="#e8e1d7", zerolinecolor="#d8d0c4"))
    return fig


def budget_donut(categories: dict, symbol: str = "₹"):
    fig = px.pie(names=list(categories), values=list(categories.values()), hole=0.55, color_discrete_sequence=PALETTE, title="Estimated cost by category")
    fig.update_traces(textinfo="percent", hovertemplate="%{label}: " + symbol + "%{value:,.0f}<extra></extra>")
    return _style(fig)


def budget_vs_estimate(total: float, budget: float, symbol: str = "₹"):
    fig = go.Figure(go.Bar(x=["Your budget", "Estimated cost"], y=[budget, total], marker_color=["#0B1F3A", "#14B8A6" if total <= budget else "#EF4444"],
                           text=[f"{symbol}{budget:,.0f}", f"{symbol}{total:,.0f}"], textposition="outside"))
    fig.update_layout(title="Budget vs estimate", yaxis_title=None)
    return _style(fig, 300)


def style_comparison(totals: dict, budget: float | None = None):
    fig = px.bar(x=list(totals), y=list(totals.values()), color=list(totals), color_discrete_sequence=PALETTE, title="Estimated total by travel style")
    if budget:
        fig.add_hline(y=budget, line_dash="dash", line_color="#EF4444", annotation_text="Your budget")
    fig.update_layout(showlegend=False, xaxis_title=None, yaxis_title=None)
    return _style(fig)


def route_comparison(routes: list[dict]):
    days = [f"Day {r['day']}" for r in routes]
    fig = go.Figure([go.Bar(name="Original", x=days, y=[r["original_km"] for r in routes], marker_color="#94A3B8"),
                     go.Bar(name="Optimised", x=days, y=[r["optimised_km"] for r in routes], marker_color="#14B8A6")])
    fig.update_layout(barmode="group", title="Daily in-city distance (km)")
    return _style(fig, 300)


def weather_chart(daily: list[dict]):
    dates = [d["date"] for d in daily]
    fig = go.Figure()
    fig.add_bar(x=dates, y=[d["rain_mm"] for d in daily], name="Rain (mm)", marker_color="#93C5FD", yaxis="y2", opacity=0.7)
    fig.add_scatter(x=dates, y=[d["temp_max"] for d in daily], name="Max °C", line=dict(color="#EF4444"))
    fig.add_scatter(x=dates, y=[d["temp_min"] for d in daily], name="Min °C", line=dict(color="#0B1F3A"))
    fig.update_layout(title="Forecast", yaxis=dict(title="°C"), yaxis2=dict(title="mm", overlaying="y", side="right", showgrid=False))
    return _style(fig)


def trip_comparison(df, column: str, title: str):
    fig = px.bar(df, x="Trip", y=column, color="Trip", color_discrete_sequence=PALETTE, title=title)
    fig.update_layout(showlegend=False, xaxis_title=None, yaxis_title=None)
    return _style(fig, 300)


def stacked_categories(df_long):
    fig = px.bar(df_long, x="Trip", y="Amount", color="Category", color_discrete_sequence=PALETTE, title="Cost breakdown per trip")
    return _style(fig)
