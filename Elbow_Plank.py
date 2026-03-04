import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime

def app():
    st.markdown(
        """
        <h1 style="color:#05757d;">Elbow Plank Tracker</h1>
        """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h3 style="font-size: 18px; color: #2a9187; font-weight: bold;">Real-Time Elbow Plank Tracker</h3>
            <p style="font-size: 16px; color: #666;">
                Track your Elbow Plank posture in real-time. Perform the elbow plank in front of your webcam, and let the AI track your posture, duration, and form live!
            </p>
        </div>
        """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Tips for a Perfect Elbow Plank</h4>
                <ul style="font-size: 16px; color: #666;">
                   <li> Maintain a Straight Line: Keep your body in a straight line from your head to your heels.</li>
                    <li>Elbow Position: Position your elbows directly beneath your shoulders to ensure proper alignment.</li>
                    <li>Core Engagement: Tighten your core to prevent your back from sagging and to maintain stability.</li>
                    <li>Leg Position: Keep your legs straight and together to engage your core and lower body effectively.</li>
                    <li>Breathe: Keep a steady breathing pattern to avoid unnecessary strain and discomfort.</li>
                </ul>
                <p style="font-size: 14px; color: #666;margin-left:20px"><i>Real-time analysis will be displayed during the exercise.</i></p>
            </div>
            """, unsafe_allow_html=True)

    with col2:
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 16px; font-weight: bold; color:#2a9187;">Elbow Plank Tutorial</h4>
                <div style="text-align: center;">
                    <img src="https://img.youtube.com/vi/cvCqWxLfZ64/hqdefault.jpg" class="video-thumbnail" style="width: 100%; height: auto; border-radius: 10px; margin-bottom: 10px;" />
                    <a href="https://www.youtube.com/watch?v=cvCqWxLfZ64" target="_blank" class="video-title" style="font-size: 14px; font-weight: bold; color: #4f0f62; text-decoration: none; display: block; margin-top: 10px;">Elbow Plank Tutorial</a>
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">How to Perform Elbow Plank in Front of the Camera</h4>
            <ul style="font-size: 16px; color: #666;">
                <li>Ensure your body is in a straight line from head to heels.</li>
                <li>Position the camera to capture your form effectively, ensuring your elbows are directly beneath your shoulders.</li>
                <li>Start the virtual coach to begin tracking your form and timing.</li>
                <li>Make sure your posture is correct and the camera captures your full elbow plank movement clearly.</li>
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
        <h5 style="font-size: 18px; font-weight: bold; color: #333; margin-top: 10px;">Elbow Plank Duration by Level:</h5>
        <p style="font-size: 16px; color: #666;">
            {plank_duration}
        </p>
        """, unsafe_allow_html=True)

    if 'elbow_plank_start_time' not in st.session_state:
        st.session_state.elbow_plank_start_time = None
        st.session_state.elbow_plank_end_time = None

    if st.button("Start Elbow Plank"):
        st.session_state.elbow_plank_start_time = datetime.now()
        st.success(f"Elbow Plank started at {st.session_state.elbow_plank_start_time.strftime('%Y-%m-%d %H:%M:%S')}")

    if st.button("End Elbow Plank"):
        if st.session_state.elbow_plank_start_time is not None:
            st.session_state.elbow_plank_end_time = datetime.now()
            st.success(f"Elbow Plank ended at {st.session_state.elbow_plank_end_time.strftime('%Y-%m-%d %H:%M:%S')}")
            duration = st.session_state.elbow_plank_end_time - st.session_state.elbow_plank_start_time
            st.markdown(f"""
            <h5 style="font-size: 18px; font-weight: bold; color: #333; margin-top: 10px;">Total Duration:</h5>
            <p style="font-size: 16px; color: #666;">
                You held the elbow plank for: {duration.seconds} seconds.
            </p>
            """, unsafe_allow_html=True)
        else:
            st.error("Please start the plank before ending.")

    components.html(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color: #2a9187;">Start Your Camera</h4>
            <p style="font-size: 16px; color: #666;">Allow access to your camera and perform the elbow plank in front of it.</p>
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
