"""One Plotly look for every chart, and one fixed colour per exercise.

Use:   fig = px.bar(..., color="exercise", color_discrete_map=charts.EXERCISE_COLOURS_BY_NAME)
       charts.show(fig)

The template sets the fonts, a transparent background (so charts sit on the light or
dark page), soft grid lines and the colourway. Text colours are left to Streamlit's
chart theme so they follow light/dark mode. Keep EXERCISE_COLOURS in sync with
chartCategoricalColors in .streamlit/config.toml (used by st.* native charts).
"""
from __future__ import annotations

import streamlit as st

from backend.catalog import EXERCISES

BRAND = "#0c9c95"
ACCENT = "#ff7a59"

# Fixed per exercise, distinguishable for common colour-vision deficiencies when paired
# with the legend/labels (charts always show the exercise name too).
EXERCISE_COLOURS = {
    "push_ups": "#0c9c95",        # brand teal
    "forward_lunges": "#ff7a59",  # coral
    "reverse_lunges": "#8b5cf6",  # violet
    "full_plank": "#e0a100",      # amber
    "elbow_plank": "#3b82f6",     # blue
}
EXERCISE_COLOURS_BY_NAME = {EXERCISES[slug]["name"]: colour for slug, colour in EXERCISE_COLOURS.items()
                            if slug in EXERCISES}
OTHER_COLOURS = ["#64748b", "#14b8a6", "#f43f5e"]  # anything that isn't an exercise

FONT = "Inter, sans-serif"
HEADING_FONT = "Outfit, Inter, sans-serif"
TEMPLATE_NAME = "trackit"


def exercise_colour(slug_or_name: str) -> str:
    return EXERCISE_COLOURS.get(slug_or_name) or EXERCISE_COLOURS_BY_NAME.get(slug_or_name, BRAND)


def _register() -> bool:
    """Register the 'trackit' Plotly template (once per process). False if plotly is missing."""
    try:
        import plotly.graph_objects as go
        import plotly.io as pio
    except ImportError:
        return False
    if TEMPLATE_NAME in pio.templates:
        return True
    grid = "rgba(128, 128, 128, 0.18)"
    pio.templates[TEMPLATE_NAME] = go.layout.Template(layout=go.Layout(
        font=dict(family=FONT, size=13),
        title=dict(font=dict(family=HEADING_FONT, size=18)),
        colorway=list(EXERCISE_COLOURS.values()) + OTHER_COLOURS,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=30, b=10),
        hovermode="x unified",
        hoverlabel=dict(font=dict(family=FONT)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title_text=""),
        xaxis=dict(showgrid=False, zeroline=False, linecolor=grid),
        yaxis=dict(gridcolor=grid, zeroline=False),
        bargap=0.25,
    ))
    return True


def apply(fig):
    """Give a Plotly figure the TrackiT template; returns the figure."""
    if _register():
        fig.update_layout(template=TEMPLATE_NAME)
    return fig


def show(fig, **kwargs) -> None:
    """st.plotly_chart with the TrackiT template, full width."""
    st.plotly_chart(apply(fig), width="stretch", **kwargs)
