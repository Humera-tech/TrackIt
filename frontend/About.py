"""About (everyone): the story, how the AI works in simple steps, privacy and the
tech stack."""
import streamlit as st

from config import IMAGES_DIR, SUPPORT_EMAIL
from frontend import nav, ui
from frontend.ui import page_header

HOW_IT_WORKS = [
    (":material/accessibility:", "Find your body",
     "Each video frame goes to a pose model (Google MediaPipe) that marks 33 points: shoulders, "
     "elbows, hips, knees, ankles."),
    (":material/straighten:", "Measure angles",
     "TrackiT measures the angles between those points: how bent your elbow is, or whether "
     "shoulders, hips and ankles form a straight line."),
    (":material/repeat:", "Count and check",
     "A rep counts when you go all the way down and back up. A position must hold for a few frames, "
     "so a flicker can't add a false rep."),
    (":material/verified:", "Score your form",
     "Your form score is the share of tracked frames where your form was good, from 0 to 100."),
]

EXTRA = [
    (":material/accessibility_new:", "Posture Fixer",
     "Compares your neck angle, shoulder level and upright height with your own calibrated baseline, "
     "so it adapts to your body and camera."),
    (":material/forum:", "Coach chat",
     "Your question, your recent chat and a short summary of your numbers go to an AI language model, "
     "which writes the answer. General fitness tips, not medical advice."),
]

TECH = [
    ("Python", ":material/code:"), ("Streamlit", ":material/web:"),
    ("MediaPipe Pose", ":material/accessibility:"), ("OpenCV", ":material/photo_camera:"),
    ("streamlit-webrtc", ":material/videocam:"), ("SQLAlchemy", ":material/database:"),
    ("SQLite / Postgres", ":material/storage:"), ("bcrypt", ":material/lock:"),
    ("Plotly", ":material/bar_chart:"), ("pandas", ":material/table_chart:"),
    ("Gemini · OpenAI · Claude", ":material/smart_toy:"),
]


def run():
    page_header("About TrackiT", "Your AI-powered workout partner: what it does, how it works and how your "
                "data is handled.", ":material/info:")

    story, picture = st.columns([3, 2], gap="large", vertical_alignment="center")
    with story:
        ui.section("Our story", None, ":material/auto_stories:")
        st.write("Training at home is convenient, but nobody checks your form. You don't know if a rep "
                 "counted, if your plank is straight, or if you're getting better. And at a desk, posture "
                 "slips without you noticing.")
        st.write("TrackiT gives you a coach that watches through your webcam: it counts reps, scores your "
                 "form, nudges you when you slouch and shows your progress over time.")
    with picture:
        st.image(str(IMAGES_DIR / "aifitness.png"), width="stretch",
                 alt="Illustration of AI-assisted fitness training")

    st.space("medium")
    ui.section("How the AI coach works", "Four simple steps, many times a second.", ":material/psychology:")
    ui.step_list(HOW_IT_WORKS)
    for col, (icon, title, text) in zip(st.columns(len(EXTRA)), EXTRA):
        with col, st.container(border=True, height="stretch"):
            st.markdown(f"#### {icon} {title}")
            st.write(text)

    st.space("medium")
    ui.section("Your privacy", None, ":material/shield:")
    left, right = st.columns(2)
    with left, st.container(border=True, height="stretch"):
        st.markdown("#### :material/videocam_off: Video is never saved")
        st.write("Camera video is analysed live, frame by frame, and thrown away. Uploaded videos are read "
                 "once to analyse them and deleted straight after. No images or recordings are stored.")
    with right, st.container(border=True, height="stretch"):
        st.markdown("#### :material/folder_shared: What we store")
        st.write("Your account (username, email, timezone, plan and a securely hashed password), workouts, "
                 "posture sessions, booked meetings and coach chat messages. Deleting your account on the "
                 "Account page deletes all of it.")
    st.caption("When you use the coach chat, your messages and a summary of your workout numbers (never your "
               "email or password) are sent to the AI provider to generate the reply.")

    st.space("medium")
    ui.section("Tech stack", None, ":material/build:")
    st.markdown(" ".join(f":blue-badge[{icon} {name}]" for name, icon in TECH))

    st.divider()
    st.write(f"Questions or feedback? Email [{SUPPORT_EMAIL}](mailto:{SUPPORT_EMAIL}).")
    if nav.available("community"):
        ui.secondary_link("community", "Go to Community", icon=":material/groups:")
    else:
        ui.cta_link("account", "Create a free account", icon=":material/person_add:")


if __name__ == "__main__":
    run()
