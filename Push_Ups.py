import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime

def app():
    st.markdown(
        """
        <h1 style="color:#05757d;">Push-Up Tracker</h1>
        """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h3 style="font-size: 18px; color: #2a9187; font-weight: bold;">Real-Time Push-Up Tracker</h3>
            <p style="font-size: 16px; color: #666;">
                Track your push-ups in real-time. Perform the push-ups in front of your webcam, and let the AI track your posture, count, and form live!
            </p>
        </div>
        """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Tips for a Perfect Push-Up</h4>
                <ul style="font-size: 16px; color: #666;">
                   <li> Maintain a Straight Line: Keep your body in a straight line from your head to your heels throughout the movement.</li>
                    <li>Hand Placement: Position your hands slightly wider than shoulder-width apart.</li>
                    <li>Elbow Position: Lower your body while keeping your elbows at a 45-degree angle to your body to avoid strain on the shoulders.</li>
                    <li>Engage Your Core: Tighten your core to maintain stability and prevent sagging in your lower back.</li>
                    <li>Controlled Movement: Perform the movement in a controlled manner, avoiding rapid movements that can strain your muscles or lead to improper form.</li>
                </ul>
                <p style="font-size: 14px; color: #666;margin-left:20px"><i>Real-time analysis will be displayed during the exercise.</i></p>
            </div>
            """, unsafe_allow_html=True)

    with col2:
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 16px; font-weight: bold; color:#2a9187;">Push-Up Tutorial</h4>
                <div style="text-align: center;">
                    <img src="https://img.youtube.com/vi/EjEiZZ4VNrE/hqdefault.jpg" class="video-thumbnail" style="width: 100%; height: auto; border-radius: 10px; margin-bottom: 10px;" />
                    <a href="https://www.youtube.com/watch?v=EjEiZZ4VNrE" target="_blank" class="video-title" style="font-size: 14px; font-weight: bold; color: #4f0f62; text-decoration: none; display: block; margin-top: 10px;">Push-Up Tutorial</a>
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">How to Perform Push-Ups in Front of the Camera</h4>
            <ul style="font-size: 16px; color: #666;">
                <li>Face forward to the camera.</li>
                <li>Align your body and ensure the camera can capture your full range of motion.</li>
                <li>Start the virtual coach to begin tracking your form and count.</li>
                <li>Make sure your posture is correct and the camera captures your push-up movement clearly.</li>
            </ul>
            <p style="font-size: 14px; color: #666;">You can start the real-time tracking by facing the camera.</p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown(
        """
        <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Select Your Level</h4>
        """, unsafe_allow_html=True)

    level = st.selectbox("Choose your level:", options=["Beginner", "Intermediate", "Advanced"])

    if level == "Beginner":
        push_up_count = "You should perform 5-10 push-ups."
    elif level == "Intermediate":
        push_up_count = "You should perform 15-20 push-ups."
    else:
        push_up_count = "You should perform 25-30 push-ups."

    st.markdown(f"""
        <h5 style="font-size: 18px; font-weight: bold; color: #333; margin-top: 10px;">Push-Up Counts by Level:</h5>
        <p style="font-size: 16px; color: #666;">
            {push_up_count}
        </p>
        """, unsafe_allow_html=True)

    if 'push_up_start_time' not in st.session_state:
        st.session_state.push_up_start_time = None
        st.session_state.push_up_end_time = None

    if st.button("Start Push-Ups"):
        st.session_state.push_up_start_time = datetime.now()
        st.success(f"Push-Ups started at {st.session_state.push_up_start_time.strftime('%Y-%m-%d %H:%M:%S')}")

    if st.button("End Push-Ups"):
        if st.session_state.push_up_start_time is not None:
            st.session_state.push_up_end_time = datetime.now()
            st.success(f"Push-Ups ended at {st.session_state.push_up_end_time.strftime('%Y-%m-%d %H:%M:%S')}")
            duration = st.session_state.push_up_end_time - st.session_state.push_up_start_time
            st.markdown(f"""
            <h5 style="font-size: 18px; font-weight: bold; color: #333; margin-top: 10px;">Total Duration:</h5>
            <p style="font-size: 16px; color: #666;">
                You performed push-ups for: {duration.seconds} seconds.
            </p>
            """, unsafe_allow_html=True)
        else:
            st.error("Please start the push-ups before ending.")

    components.html(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color: #2a9187;">Start Your Camera</h4>
            <p style="font-size: 16px; color: #666;">Allow access to your camera and perform push-ups in front of it.</p>
            <button style="background-color: #28a745; color: white; padding: 10px; border: none; border-radius: 5px; cursor: pointer;">
                Start Virtual Coach
            </button>
            <p style="font-size: 16px; color: #666;">Real-time analysis will be displayed as you exercise.</p>
        </div>
        """,
        height=280
    )

if __name__ == "__main__":
    app()
