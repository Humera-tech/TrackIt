import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime

def app():
    st.markdown(
        """
        <h1 style="color:#05757d;">Full Plank Tracker</h1>
        """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h3 style="font-size: 18px; color: #2a9187; font-weight: bold;">Real-Time Full Plank Tracker</h3>
            <p style="font-size: 16px; color: #666;">
                Track your Full Plank posture in real-time. Perform the plank in front of your webcam, and let the AI track your posture, duration, and form live!
            </p>
        </div>
        """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Tips for a Perfect Full Plank</h4>
                <ul style="font-size: 16px; color: #666;">
                   <li> Maintain a Straight Line: Keep your body in a straight line from your head to your heels, avoiding sagging or piking.</li>
                    <li>Core Engagement: Tighten your core to maintain balance and avoid arching your back.</li>
                    <li>Hand and Elbow Placement: Ensure your elbows are directly under your shoulders and your hands are flat on the ground.</li>
                    <li>Neck Alignment: Keep your neck neutral and avoid looking up or letting your head drop.</li>
                    <li>Breathe: Focus on deep, controlled breaths to avoid strain and help you hold the position longer.</li>
                </ul>
                <p style="font-size: 14px; color: #666;margin-left:20px"><i>Real-time analysis will be displayed during the exercise.</i></p>
            </div>
            """, unsafe_allow_html=True)

    with col2:
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 16px; font-weight: bold; color:#2a9187;">Full Plank Tutorial</h4>
                <div style="text-align: center;">
                    <img src="https://img.youtube.com/vi/TgmxVp5dCuM/hqdefault.jpg" class="video-thumbnail" style="width: 100%; height: auto; border-radius: 10px; margin-bottom: 10px;" />
                    <a href="https://www.youtube.com/watch?v=TgmxVp5dCuM" target="_blank" class="video-title" style="font-size: 14px; font-weight: bold; color: #4f0f62; text-decoration: none; display: block; margin-top: 10px;">Full Plank Tutorial</a>
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">How to Perform Full Plank in Front of the Camera</h4>
            <ul style="font-size: 16px; color: #666;">
                <li>Ensure your body is in a straight line from head to heels.</li>
                <li>Align the camera to capture the entire body to monitor your form effectively.</li>
                <li>Start the virtual coach to begin tracking your form and timing.</li>
                <li>Make sure your posture is correct and the camera captures your full plank movement clearly.</li>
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
        plank_duration = "Hold the plank for 20-30 seconds."
    elif level == "Intermediate":
        plank_duration = "Hold the plank for 45-60 seconds."
    else:
        plank_duration = "Hold the plank for 1-2 minutes."

    st.markdown(f"""
        <h5 style="font-size: 18px; font-weight: bold; color: #333; margin-top: 10px;">Full Plank Duration by Level:</h5>
        <p style="font-size: 16px; color: #666;">
            {plank_duration}
        </p>
        """, unsafe_allow_html=True)

    if 'plank_start_time' not in st.session_state:
        st.session_state.plank_start_time = None
        st.session_state.plank_end_time = None

    if st.button("Start Plank"):
        st.session_state.plank_start_time = datetime.now()
        st.success(f"Plank started at {st.session_state.plank_start_time.strftime('%Y-%m-%d %H:%M:%S')}")

    if st.button("End Plank"):
        if st.session_state.plank_start_time is not None:
            st.session_state.plank_end_time = datetime.now()
            st.success(f"Plank ended at {st.session_state.plank_end_time.strftime('%Y-%m-%d %H:%M:%S')}")
            duration = st.session_state.plank_end_time - st.session_state.plank_start_time
            st.markdown(f"""
            <h5 style="font-size: 18px; font-weight: bold; color: #333; margin-top: 10px;">Total Duration:</h5>
            <p style="font-size: 16px; color: #666;">
                You held the plank for: {duration.seconds} seconds.
            </p>
            """, unsafe_allow_html=True)
        else:
            st.error("Please start the plank before ending.")

    components.html(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color: #2a9187;">Start Your Camera</h4>
            <p style="font-size: 16px; color: #666;">Allow access to your camera and perform the plank in front of it.</p>
            <button style="background-color: #28a745; color: white; padding: 10px; border: none; border-radius: 5px; cursor: pointer;">
                Start Virtual Coach
            </button>
            <p style="font-size: 16px; color: #666;">Real-time analysis will be displayed as you exercise.</p>
        </div>
        """,
        height=280
    )

if __name__== "__main__":
    app()
