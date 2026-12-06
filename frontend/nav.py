"""Page registry and navigation (st.navigation + st.Page).

Every page is described once in PAGES. app.py calls build(user) on each run to get
the sidebar menu for that visitor:

- logged out: Overview (Home, About) and Account only (members' pages stay registered
  but hidden, so a bookmark or a just-logged-out tab shows a log-in screen instead of
  Streamlit's "page not found");
- Free: every section, Premium pages show a lock icon and open a friendly upgrade
  screen instead of the page;
- Premium: everything unlocked.

Other modules link to pages by key with link() / switch(); a link to a page the
visitor can't reach (e.g. Dashboard while logged out) points at Account instead.
Page modules are imported only when their page runs, so this module has no import
cycles with them.
"""
from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Callable

import streamlit as st

from backend.catalog import EXERCISES
from backend.models import User

LOCK_ICON = ":material/lock:"
AVAILABLE_KEY = "_nav_available"   # page keys in this run's menu (set by build())
ACCOUNT_SECTION_PARAM = "section"  # ?section=plan opens the Plan section on Account


@dataclass(frozen=True)
class PageSpec:
    key: str
    title: str
    icon: str            # Material icon shown in the menu
    url_path: str
    target: str          # "module:function" (or "exercise:<slug>")
    access: str          # "public" | "login" | "premium"
    section: str         # menu group
    pitch: str = ""      # one line for the upgrade screen
    hidden: bool = False  # reachable by link, not listed in the menu


# Material icon per exercise, also used on the Exercises hub.
EXERCISE_ICONS = {
    "push_ups": ":material/fitness_center:",
    "forward_lunges": ":material/directions_walk:",
    "reverse_lunges": ":material/directions_run:",
    "full_plank": ":material/horizontal_rule:",
    "elbow_plank": ":material/self_improvement:",
}

SECTIONS = ("Overview", "Train", "Insights", "Support", "Account")

PAGES: dict[str, PageSpec] = {spec.key: spec for spec in [
    PageSpec("home", "Home", ":material/home:", "home", "frontend.Home:run", "public", "Overview"),
    PageSpec("about", "About", ":material/info:", "about", "frontend.About:run", "public", "Overview"),
    PageSpec("exercises", "Exercises", ":material/fitness_center:", "exercises", "frontend.exercises:hub",
             "premium", "Train", "Five guided exercises with level targets, a timer and your personal bests."),
    PageSpec("reps", "Reps", ":material/format_list_numbered:", "reps", "frontend.Reps:app",
             "premium", "Train", "Log every exercise from one compact page."),
    PageSpec("posture", "Posture Fixer", ":material/accessibility_new:", "posture",
             "frontend.Posture_fixture:app", "premium", "Train",
             "Calibrate your best sitting posture and get a nudge when you slouch."),
    PageSpec("dashboard", "Dashboard", ":material/monitoring:", "dashboard", "frontend.Dashboard:app",
             "premium", "Insights", "Streaks, personal bests, charts and your weekly posture summary."),
    PageSpec("chat", "Coach chat", ":material/forum:", "coach-chat", "frontend.Chatbot:app",
             "premium", "Insights", "Ask TrackiT Coach about form, plans or food. It knows your progress."),
    PageSpec("meetings", "Meetings", ":material/video_call:", "meetings", "frontend.Virtual_Meetings:app",
             "premium", "Support", "Book a 30-minute video call with a coach, in your own timezone."),
    PageSpec("blogs", "Blogs", ":material/menu_book:", "blogs", "frontend.Blogs:app", "login", "Support"),
    PageSpec("community", "Community", ":material/groups:", "community", "frontend.CommunitySupport:app",
             "login", "Support"),
    PageSpec("account", "Account", ":material/account_circle:", "account", "frontend.account:run",
             "public", "Account"),
    # One hidden page per exercise, opened from the Exercises hub.
    *[PageSpec(f"ex_{slug}", ex["name"], EXERCISE_ICONS.get(slug, ":material/fitness_center:"),
               slug.replace("_", "-"), f"exercise:{slug}", "premium", "Train",
               "Guided tracker with a timer and the Virtual Coach.", hidden=True)
      for slug, ex in EXERCISES.items()],
]}


# ---- access -------------------------------------------------------------------
def can_open(spec: PageSpec, user: User | None) -> bool:
    """True if the page content (not the upgrade screen) can be shown."""
    if spec.access == "public":
        return True
    if user is None:
        return False
    return spec.access == "login" or user.access_level == "premium"


def in_menu(spec: PageSpec, user: User | None) -> bool:
    """Listed in the sidebar? Logged out: public pages only. Logged in: everything
    except the per-exercise pages (locked pages included)."""
    return not spec.hidden and (spec.access == "public" or user is not None)


def _title(spec: PageSpec, user: User | None) -> str:
    if spec.key == "account" and user is None:
        return "Log in / Sign up"
    return spec.title


def _icon(spec: PageSpec, user: User | None) -> str:
    if spec.key == "account" and user is None:
        return ":material/login:"
    return spec.icon if can_open(spec, user) else LOCK_ICON


# ---- running a page -----------------------------------------------------------
def _target(spec: PageSpec) -> Callable[[], None]:
    kind, _, name = spec.target.partition(":")
    if kind == "exercise":
        from frontend.exercises import exercise_page
        return lambda: exercise_page(name)
    return getattr(importlib.import_module(kind), name)


def _runner(spec: PageSpec) -> Callable[[], None]:
    def run() -> None:
        from frontend.auth_helpers import current_user

        user = current_user()
        if spec.access != "public" and user is None:
            login_screen(spec)
            return
        if spec.access == "premium" and user.access_level != "premium":
            upgrade_screen(spec)
            return
        _target(spec)()
    run.__name__ = f"page_{spec.key}"
    return run


def _page(spec: PageSpec, user: User | None) -> st.Page:
    return st.Page(_runner(spec), title=_title(spec, user), icon=_icon(spec, user),
                   url_path=spec.url_path, default=spec.key == "home",
                   visibility="visible" if in_menu(spec, user) else "hidden",
                   help="Premium feature" if user is not None and not can_open(spec, user) else None)


def build(user: User | None) -> dict[str, list[st.Page]]:
    """The grouped menu for st.navigation. Also remembers which keys are linkable."""
    menu: dict[str, list[st.Page]] = {section: [] for section in SECTIONS}
    available = set()
    for spec in PAGES.values():
        # Pages hidden from a logged-out visitor go under Overview, so the sidebar never
        # shows a section heading with nothing in it.
        section = spec.section if user is not None or in_menu(spec, user) else SECTIONS[0]
        menu[section].append(_page(spec, user))
        if spec.access == "public" or user is not None:
            available.add(spec.key)
    st.session_state[AVAILABLE_KEY] = available
    return {section: pages for section, pages in menu.items() if pages}


# ---- links --------------------------------------------------------------------
def available(key: str) -> bool:
    return key in st.session_state.get(AVAILABLE_KEY, ())


def _resolve(key: str) -> str:
    """The page to actually open: Account when `key` isn't in this visitor's menu."""
    return key if available(key) else "account"


def page_for(key: str) -> st.Page:
    """A Page object matching the one registered for `key`: Streamlit matches pages by
    url_path, so title/icon here don't matter (link() passes its own label and icon)."""
    return _page(PAGES[_resolve(key)], None)


def link(key: str, label: str | None = None, icon: str | None = None, *,
         query: dict[str, str] | None = None, width: str = "content", help: str | None = None) -> None:
    """st.page_link to a page by key (falls back to Account for visitors who can't open it)."""
    spec = PAGES[key]
    target = PAGES[_resolve(key)]
    st.page_link(page_for(key), label=label or spec.title, icon=icon or target.icon,
                 query_params=query, width=width, help=help)


def switch(key: str, query: dict[str, str] | None = None) -> None:
    """st.switch_page by key (not inside widget callbacks)."""
    st.switch_page(page_for(key), query_params=query)


# ---- log-in and upgrade screens ---------------------------------------------------
def login_screen(spec: PageSpec) -> None:
    """Shown when a logged-out visitor opens a members' page (bookmark, old tab)."""
    from frontend import ui

    ui.page_header(spec.title, "Log in to continue.", spec.icon)
    _, middle, _ = st.columns([1, 3, 1])
    with middle, st.container(border=True):
        st.markdown(f"### :material/lock: Log in to open {spec.title}")
        st.write("Create a free account or log in. It takes less than a minute.")
        with st.container(horizontal=True):
            ui.cta_link("account", "Log in / Sign up", icon=":material/login:")
            link("home", "Back to Home", icon=":material/arrow_back:")



def upgrade_screen(spec: PageSpec) -> None:
    """Friendly 'this is Premium' screen for Free users (shown instead of an error)."""
    from frontend import ui

    ui.page_header(spec.title, "Part of TrackiT Premium.", spec.icon)
    _, middle, _ = st.columns([1, 3, 1])
    with middle, st.container(border=True):
        st.markdown(f"### :material/lock: Unlock {spec.title}")
        ui.plan_badge("Premium")
        if spec.pitch:
            st.write(spec.pitch)
        st.write("Premium also includes the Virtual Coach, Posture Fixer, Dashboard, coach chat and "
                 "coach meetings.")
        with st.container(horizontal=True):
            ui.cta_link("account", "See Premium plans", icon=":material/star:",
                        query={ACCOUNT_SECTION_PARAM: "plan"})
            link("home", "Back to Home", icon=":material/arrow_back:")
