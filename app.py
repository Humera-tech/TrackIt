"""TrackiT entry point: page setup, database start-up, login from cookie, the
grouped sidebar menu (st.navigation) and the shared sidebar (logo, user, log out).

Pages and access rules live in frontend/nav.py.
"""
import logging

import streamlit as st

import config


def _streamlit_secrets() -> dict:
    """st.secrets as a dict ({} when there is no secrets file / no secrets set)."""
    try:
        return st.secrets.to_dict()
    except Exception:
        return {}


# Hand the secrets to the backend before anything else reads them (it doesn't import streamlit).
config.use_secrets(_streamlit_secrets())

from backend.db import init_db  # noqa: E402
from backend.migrate import MigrationError  # noqa: E402
from config import IMAGES_DIR, STATIC_DIR  # noqa: E402
from frontend import auth_cookie, nav, ui  # noqa: E402
from frontend.auth_helpers import current_user, logout, plan_label, show_flash  # noqa: E402
from frontend.messages import show_pending_toasts  # noqa: E402

st.set_page_config(
    page_title="TrackiT",
    page_icon=str(IMAGES_DIR / "favicon.png"),
    layout="wide",
)

# Console logging for the whole app (basicConfig does nothing if already configured).
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@st.cache_resource(show_spinner="Preparing database...")
def init_database() -> dict[str, int]:
    """Upgrade/create tables and seed reference data once per server process."""
    return init_db()


@st.cache_resource(show_spinner="Downloading the pose model...")
def ensure_pose_model() -> bool:
    """Optional: download the MediaPipe model once per server process when the setting
    download_model_on_start is on (handy on hosts without a shell). Failures are only
    logged; the camera pages still offer a download button."""
    if not config.download_model_on_start() or config.POSE_MODEL_PATH.exists():
        return config.POSE_MODEL_PATH.exists()
    from backend.pose.model_file import ModelDownloadError, download_model
    try:
        download_model()
        logging.getLogger("trackit").info("Downloaded the pose model to %s", config.POSE_MODEL_PATH)
        return True
    except ModelDownloadError:
        logging.getLogger("trackit").exception("Pose model download at startup failed")
        return False


try:
    init_database()
except MigrationError as exc:  # safe to show: explains what to do, contains no secrets
    logging.getLogger("trackit").error("Database upgrade stopped: %s", exc)
    st.error(f"The database needs an upgrade that can't be done automatically. {exc}")
    st.stop()
except Exception:  # details (which may include the database URL) go to the log only
    logging.getLogger("trackit").exception("Database setup failed")
    st.error("The database could not be opened. Please check the server logs.")
    st.stop()
ensure_pose_model()

# Logo + gradient "TrackiT" wordmark at the top of the sidebar; the icon alone when collapsed.
st.logo(str(IMAGES_DIR / "trackit_wordmark.svg"), size=44, link=None,
        icon_image=str(IMAGES_DIR / "favicon.png"))

# Who is this? The database is read on every run; "remember me" is tried once per session.
user = current_user()
if user is None:
    user = auth_cookie.try_cookie_login()

page = st.navigation(nav.build(user), position="sidebar", expanded=True)

with st.sidebar:
    if user is not None:
        ui.user_chip(user.username, plan_label(user))
        if st.button("Log out", icon=":material/logout:", width="stretch", key="sidebar_logout"):
            auth_cookie.forget()  # delete the remember-me cookie and revoke its token
            logout()
            nav.switch("home")  # reruns on Home (the cookie deletion runs there)
    auth_cookie.render_cookie_ops()  # applies a queued cookie change (invisible)

show_flash()  # one-time messages (logged out, welcome, plan changed, ...)
show_pending_toasts()  # toasts queued just before an st.rerun()

page.run()

# Design-system CSS: only what the theme in .streamlit/config.toml can't do. This is the
# app's one raw-HTML spot: Streamlit 1.68 strips <style> from st.html, and a style-only
# st.html never reaches the page, so the stylesheet goes in through st.markdown. The
# CSS is our own static file, never user input.
st.markdown(f"<style>{(STATIC_DIR / 'styles.css').read_text(encoding='utf-8')}</style>",
            unsafe_allow_html=True)
