import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime

def app():
    st.markdown(
        """
        <h1 style="color:#05757d;">Reverse Lunges Tracker</h1>
        """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h3 style="font-size: 18px; color:#05757d; font-weight: bold;">Real-Time Reverse Lunges Tracker</h3>
            <p style="font-size: 16px; color: #666;">
                Track your Reverse Lunges in real time. Perform lunges in front of your webcam, and let the AI count your reps and analyze your form live!
            </p>
        </div>
        """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        # Tips Section
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 18px; font-weight: bold; color:#05757d;">Tips for Perfect Reverse Lunges</h4>
                <ul style="font-size: 16px; color: #666;">
                    <li>Proper Step: Step back with a long stride, ensuring that your front knee stays over your ankle (not extending beyond your toes) while your back knee nearly touches the ground.</li>
                    <li>Chest Up: Keep your chest lifted and shoulders back to maintain a strong, upright posture.</li>
                    <li>Engage Your Core: Tighten your core to maintain balance and stability throughout the movement.</li>
                    <li>Push from Your Heel: Push back up through the heel of your front foot to return to the standing position.</li>
                    <li>Controlled Movement: Perform the lunge with controlled movement—don’t rush through the exercise.</li>
                </ul>
                <p style="font-size: 15px; color: #666;padding-left:20px"><i>Real-time analysis will be displayed as you exercise.</i></p>
            </div>
            """, unsafe_allow_html=True)

    with col2:
        st.markdown(
            """
            <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; height: 100%;">
                <h4 style="font-size: 16px; font-weight: bold; color:#05757d;">Reverse Lunges Tutorial</h4>
                <div style="text-align: center;">
                    <img src="https://img.youtube.com/vi/CVtF9OeXs6A/hqdefault.jpg" class="video-thumbnail" style="width: 100%; height: auto; border-radius: 10px; margin-bottom: 10px;" />
                    <a href="https://www.youtube.com/watch?v=CVtF9OeXs6A" target="_blank" class="video-title" style="font-size: 14px; font-weight: bold; color: #4f0f62; text-decoration: none; display: block; margin-top: 10px;">Reverse Lunges Tutorial</a>
                </div>
            </div>
            """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#05757d;">How to Perform Reverse Lunges in Front of the Camera</h4>
            <ul style="font-size: 16px; color: #666;">
                <li>Stand tall with your feet hip-width apart.</li>
                <li>Ensure your camera captures your full body and the reverse lunge motion.</li>
                <li>Start the virtual coach to begin tracking your lunges.</li>
                <li>Maintain proper form and steady movement as you step backward into a lunge.</li>
            </ul>
            <p style="font-size: 14px; color: #666;">You can start real-time tracking by facing the camera and performing the reverse lunge.</p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown(
        """
        <h4 style="font-size: 16px; font-weight: bold; color:#05757d;">Select Your Reverse Lunge Level</h4>
        """, unsafe_allow_html=True)

    level = st.selectbox("Choose your level:", options=["Beginner", "Intermediate", "Advanced"])

    if level == "Beginner":
        lunge_target = "You should perform 10-15 lunges (5-7 per leg)."
    elif level == "Intermediate":
        lunge_target = "You should perform 20-30 lunges (10-15 per leg)."
    else:
        lunge_target = "You should perform 40-50 lunges (20-25 per leg)."

    st.markdown(f"""
        <h5 style="font-size: 16px; font-weight: bold; color: #333; margin-top: 10px;">Lunge Targets by Level:</h5>
        <p style="font-size: 16px; color: #666;">
            {lunge_target}
        </p>
        """, unsafe_allow_html=True)

    # Track the time
    if "start_time" not in st.session_state:
        st.session_state.start_time = None
        st.session_state.end_time = None

    if st.button("Start Reverse Lunge"):
        st.session_state.start_time = datetime.now()
        st.session_state.end_time = None
        st.write(f"Reverse Lunge started at: {st.session_state.start_time.strftime('%H:%M:%S')}")

    if st.button("End Reverse Lunge"):
        if st.session_state.start_time:
            st.session_state.end_time = datetime.now()
            start_time = st.session_state.start_time
            end_time = st.session_state.end_time
            duration = (end_time - start_time).seconds
            st.write(f"Reverse Lunge ended at: {st.session_state.end_time.strftime('%H:%M:%S')}")
            st.write(f"Total Duration: {duration} seconds")
        else:
            st.write("You need to start the reverse lunge first.")

    components.html(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-top: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#05757d;">Start Your Camera</h4>
            <p style="font-size: 16px; color: #666;">Allow access to your camera and perform Reverse Lunges in front of it.</p>
            <button style="background-color: #28a745; color: white; padding: 10px; border: none; border-radius: 5px; cursor: pointer;">
                Start Virtual Coach
            </button>
            <p style="font-size: 14px; color: #666;">Real-time rep counting will be displayed as you perform your reverse lunges.</p>
        </div>
        """,
        height=280
    )

if __name__ == "__main__":
    app()
