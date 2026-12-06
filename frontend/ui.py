"""TrackiT design system: the small set of building blocks every page uses.

Colours, fonts and radius come from the theme (.streamlit/config.toml); the few
things the theme can't do live in static/styles.css. Rules followed here:
- meaning is never colour alone: every badge/callout carries an icon and text;
- icons are Material Symbols (":material/name:") so they match the menu;
- links to other pages go through frontend.nav (st.page_link), never raw URLs.
"""
from __future__ import annotations

import re
from typing import Iterable, Sequence

import streamlit as st

# plan -> (icon, badge colour). Premium uses the warm accent.
PLAN_BADGES = {
    "Premium": (":material/star:", "orange"),
    "Free": (":material/check_circle:", "blue"),
}

# callout kind -> (Streamlit element, icon)
_CALLOUTS = {
    "info": (st.info, ":material/info:"),
    "tip": (st.info, ":material/lightbulb:"),
    "success": (st.success, ":material/check_circle:"),
    "warning": (st.warning, ":material/warning:"),
    "error": (st.error, ":material/error:"),
}

# chip tone -> (badge colour, icon). Used for feedback chips (form cues, status).
CHIP_TONES = {
    "good": ("green", ":material/check:"),
    "warn": ("orange", ":material/priority_high:"),
    "bad": ("red", ":material/close:"),
    "neutral": ("gray", ":material/radio_button_unchecked:"),
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def active_time(seconds: int | float) -> str:
    """Total active time, short enough for a stat card: '1h 05m' or '12m 30s'."""
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}h {rest // 60:02d}m" if hours else f"{rest // 60}m {rest % 60:02d}s"


# ---- headings -----------------------------------------------------------------
def page_header(title: str, caption: str, icon: str = "") -> None:
    """The standard page header: icon + title, then a one-line caption."""
    st.title(f"{icon} {title}".strip(), anchor=False)
    st.caption(caption)


def section(title: str, caption: str | None = None, icon: str = "") -> None:
    """A section heading inside a page, with an optional one-line caption."""
    st.subheader(f"{icon} {title}".strip(), anchor=False)
    if caption:
        st.caption(caption)


# ---- small pieces -------------------------------------------------------------
def plan_badge(plan: str) -> None:
    """'Free' or 'Premium' badge (icon + text, not colour alone)."""
    icon, colour = PLAN_BADGES.get(plan, PLAN_BADGES["Free"])
    st.badge(plan, icon=icon, color=colour)


def plan_badge_md(plan: str) -> str:
    """The same badge as inline markdown, for use inside a line of text."""
    icon, colour = PLAN_BADGES.get(plan, PLAN_BADGES["Free"])
    return f":{colour}-badge[{icon} {plan}]"


def chips(items: Iterable[tuple[str, str]]) -> None:
    """A wrapping row of (text, tone) chips; tone is good / warn / bad / neutral."""
    items = list(items)
    if not items:
        return
    with st.container(horizontal=True, gap="small", wrap=True):
        for text, tone in items:
            colour, icon = CHIP_TONES.get(tone, CHIP_TONES["neutral"])
            st.badge(text, icon=icon, color=colour)


def info_callout(text: str, kind: str = "info", icon: str | None = None) -> None:
    """A callout box. Kinds: info, tip, success, warning, error (each with its own icon)."""
    element, default_icon = _CALLOUTS.get(kind, _CALLOUTS["info"])
    element(text, icon=icon or default_icon)


# ---- cards --------------------------------------------------------------------
def stat_card(label: str, value, *, icon: str | None = None, help: str | None = None,
              delta=None, delta_color: str = "normal", caption: str | None = None) -> None:
    """One big number in a bordered card (st.metric; size/weight set by the theme)."""
    st.metric(label, value, delta=delta, delta_color=delta_color, help=help, icon=icon,
              border=True, height="stretch")
    if caption:
        st.caption(caption)


def stat_row(cards: Sequence[dict]) -> None:
    """Several stat cards side by side (they stack on phones). Each dict holds
    stat_card arguments: {"label": ..., "value": ..., "icon": ..., "help": ...}."""
    for col, card in zip(st.columns(len(cards)), cards):
        with col:
            stat_card(**card)


def feature_card(title: str, text: str, *, icon: str = "", plan: str | None = None,
                 link_key: str | None = None, link_label: str = "Open") -> None:
    """A feature tile: icon + title, optional plan badge, a sentence and a page link."""
    from frontend import nav

    with st.container(border=True, height="stretch"):
        st.markdown(f"#### {icon} {title}".strip())
        if plan:
            plan_badge(plan)
        st.write(text)
        if link_key:
            if nav.available(link_key):
                nav.link(link_key, link_label, icon=":material/arrow_forward:")
            else:
                nav.link(link_key, "Log in to use it", icon=":material/login:")


def empty_state(title: str, text: str, *, icon: str = ":material/inbox:",
                link_key: str | None = None, link_label: str | None = None) -> None:
    """A friendly 'nothing here yet' card with one next step."""
    from frontend import nav

    with st.container(border=True, horizontal_alignment="center"):
        st.markdown(f"### {icon}", text_alignment="center")
        st.markdown(f"**{title}**", text_alignment="center")
        st.markdown(text, text_alignment="center")
        if link_key:
            cta_link(link_key, link_label or nav.PAGES[link_key].title)


def step_list(steps: Sequence[tuple[str, str, str]]) -> None:
    """Numbered steps side by side (stacked on phones): (icon, title, text) each."""
    for number, (col, (icon, title, text)) in enumerate(zip(st.columns(len(steps)), steps), start=1):
        with col, st.container(border=True, height="stretch"):
            st.markdown(f":orange-badge[Step {number}]")
            st.markdown(f"#### {icon} {title}")
            st.write(text)


def stepper(steps: Sequence[tuple[str, str, str]], current: int) -> None:
    """A progress stepper: (icon, title, hint) per step; steps before `current` are done.
    Each step says its state in words (Done / Now / Next), not only by colour."""
    for index, (col, (icon, title, hint)) in enumerate(zip(st.columns(len(steps)), steps)):
        if index < current:
            badge = ":green-badge[:material/check: Done]"
        elif index == current:
            badge = ":orange-badge[:material/arrow_forward: Now]"
        else:
            badge = f":gray-badge[Step {index + 1}]"
        with col, st.container(border=True, height="stretch"):
            st.markdown(f"{badge}  \n**{icon} {title}**")
            st.caption(hint)


# ---- links ----------------------------------------------------------------------
def cta_link(key: str, label: str, *, icon: str | None = None, query: dict[str, str] | None = None,
             widget_key: str | None = None) -> None:
    """The warm (coral) call-to-action link to a page. Styled in static/styles.css via the
    container key prefix 'cta_'."""
    from frontend import nav

    with st.container(key=widget_key or f"cta_{key}_{_slug(label)}", width="content"):
        nav.link(key, label, icon=icon or ":material/arrow_forward:", query=query)


def secondary_link(key: str, label: str, *, icon: str | None = None,
                   query: dict[str, str] | None = None, widget_key: str | None = None) -> None:
    """An outlined link-button to a page (prefix 'ghost_' in static/styles.css)."""
    from frontend import nav

    with st.container(key=widget_key or f"ghost_{key}_{_slug(label)}", width="content"):
        nav.link(key, label, icon=icon, query=query)


# ---- sidebar --------------------------------------------------------------------
def user_chip(username: str, plan: str) -> None:
    """Who is logged in, with their plan, for the sidebar."""
    with st.container(border=True, key="user_chip"):
        st.markdown(f":material/account_circle: **{username}**")
        plan_badge(plan)
