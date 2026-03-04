import streamlit as st
from streamlit_extras.switch_page_button import switch_page

# Initialize session state
if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False

if st.session_state["logged_in"]:
    # Dashboard Page
    st.title("Dashboard")
    st.subheader("Explore Our Features")

    # Logout Button
    if st.button("Logout"):
        st.session_state["logged_in"] = False
        switch_page("Login")  # Switch to Login page

    # Sidebar with Features
    st.sidebar.title("Features")

    features = {
        "Chatbot": "chatbot",
        "Community Support": "community_support",
        "Blogs": "blogs",
        "Posture Fixer": "posture_fixer",
        "Reps Counter": "reps_counter",
        "Viral Meetings": "viral_meetings"
    }

    for feature_name, page_name in features.items():
        st.sidebar.markdown(f'<a href="/{page_name}" class="feature-item">{feature_name}</a>', unsafe_allow_html=True)
else:
    st.warning("Please log in to access the dashboard.")
