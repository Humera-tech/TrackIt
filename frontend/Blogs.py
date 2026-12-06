"""Blogs (any logged-in user): articles, videos and meal ideas from trusted sources.

Tabs per kind; a card grid where every card in a row has the same height and every
video thumbnail the same 16:9 shape (see static/styles.css, key prefix "blog_card").
"""
import streamlit as st

from frontend import data_cache, ui
from frontend.auth_helpers import require_login
from frontend.messages import safe_call
from frontend.ui import empty_state, page_header

# (tab label, resource kind, button label, icon)
TABS = [
    (":material/article: Articles", "blog", "Read the article", ":material/article:"),
    (":material/smart_display: Videos", "video", "Watch on YouTube", ":material/smart_display:"),
    (":material/restaurant: Meal ideas", "meal", "Get the recipe", ":material/restaurant:"),
]
COLUMNS = 3


def _card(item: dict, action: str, icon: str, key: str) -> None:
    with st.container(border=True, height="stretch", key=key):
        if item["thumbnail_url"]:
            st.image(item["thumbnail_url"], width="stretch", alt=f"Video thumbnail: {item['title']}")
        if item["author"]:
            st.markdown(f":gray-badge[{icon} {item['author']}]")
        st.markdown(f"#### {item['title']}")
        if item["description"]:
            st.write(item["description"])
        st.space("stretch")
        st.link_button(action, item["url"], width="stretch", icon=":material/open_in_new:",
                       help="Opens the original site in a new tab")


def app():
    if require_login(key="guard_blogs") is None:
        return
    page_header("Blogs", "Hand-picked articles, workout videos and healthy recipes from trusted sources "
                "(NHS, Mayo Clinic, Harvard Health, ACE).", ":material/menu_book:")

    for tab, (_, kind, action, icon) in zip(st.tabs([t[0] for t in TABS], key="blog_tabs"), TABS):
        with tab:
            ok, items = safe_call(data_cache.resources, kind)
            if not ok:
                continue
            if not items:
                empty_state("Nothing here yet", "New articles and videos are added from trusted sources.",
                            icon=icon)
                continue
            for row_start in range(0, len(items), COLUMNS):
                for i, (col, item) in enumerate(zip(st.columns(COLUMNS), items[row_start:row_start + COLUMNS])):
                    with col:
                        _card(item, action, icon, key=f"blog_card_{kind}_{row_start + i}")
    ui.info_callout("Links open the original site. TrackiT isn't affiliated with these sources.", "info")


if __name__ == "__main__":
    app()
