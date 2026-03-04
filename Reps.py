import streamlit as st
import streamlit.components.v1 as components
from datetime import datetime

def app():
    st.markdown(
        """
        <h1 style="color:#05757d; text-align:center;">Exercise Tracker</h1>
        <p style="font-size: 16px; text-align:center; color:#666;">Track your exercises with real-time duration and performance!</p>
        """, unsafe_allow_html=True)

    st.markdown(
        """
        <h4 style="font-size: 18px; font-weight: bold; color:#2a9187; text-align:center;">Select Your Level</h4>
        """, unsafe_allow_html=True)

    level = st.selectbox("Choose your level:", options=["Beginner", "Intermediate", "Advanced"], key="level", help="Choose your difficulty level")
    
    st.markdown(f"""
        <div style="text-align: center; font-size: 16px; color:#666;">
        <p>Your selected level: <strong>{level}</strong></p>
        </div>
    """, unsafe_allow_html=True)

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Push-Up Exercise</h4>
        </div>
        """, unsafe_allow_html=True)
    
    if 'push_up_start_time' not in st.session_state:
        st.session_state.push_up_start_time = None
        st.session_state.push_up_end_time = None

    if st.button("Start Push-Up Exercise", key="push_up_start"):
        st.session_state.push_up_start_time = datetime.now()
        st.session_state.push_up_end_time = None
        st.write(f"Push-Up exercise started at: {st.session_state.push_up_start_time.strftime('%H:%M:%S')}")

    if st.button("End Push-Up Exercise", key="push_up_end"):
        if st.session_state.push_up_start_time:
            st.session_state.push_up_end_time = datetime.now()
            start_time = st.session_state.push_up_start_time
            end_time = st.session_state.push_up_end_time
            duration = (end_time - start_time).seconds
            st.write(f"Push-Up exercise ended at: {st.session_state.push_up_end_time.strftime('%H:%M:%S')}")
            st.write(f"Total Duration: {duration} seconds")
        else:
            st.write("You need to start the Push-Up exercise first.")
    
    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Full Plank Exercise</h4>
        </div>
        """, unsafe_allow_html=True)

    if 'full_plank_start_time' not in st.session_state:
        st.session_state.full_plank_start_time = None
        st.session_state.full_plank_end_time = None

    if st.button("Start Full Plank Exercise", key="full_plank_start"):
        st.session_state.full_plank_start_time = datetime.now()
        st.session_state.full_plank_end_time = None
        st.write(f"Full Plank exercise started at: {st.session_state.full_plank_start_time.strftime('%H:%M:%S')}")

    if st.button("End Full Plank Exercise", key="full_plank_end"):
        if st.session_state.full_plank_start_time:
            st.session_state.full_plank_end_time = datetime.now()
            start_time = st.session_state.full_plank_start_time
            end_time = st.session_state.full_plank_end_time
            duration = (end_time - start_time).seconds
            st.write(f"Full Plank exercise ended at: {st.session_state.full_plank_end_time.strftime('%H:%M:%S')}")
            st.write(f"Total Duration: {duration} seconds")
        else:
            st.write("You need to start the Full Plank exercise first.")
    
    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Elbow Plank Exercise</h4>
        </div>
        """, unsafe_allow_html=True)

    if 'elbow_plank_start_time' not in st.session_state:
        st.session_state.elbow_plank_start_time = None
        st.session_state.elbow_plank_end_time = None

    if st.button("Start Elbow Plank Exercise", key="elbow_plank_start"):
        st.session_state.elbow_plank_start_time = datetime.now()
        st.session_state.elbow_plank_end_time = None
        st.write(f"Elbow Plank exercise started at: {st.session_state.elbow_plank_start_time.strftime('%H:%M:%S')}")

    if st.button("End Elbow Plank Exercise", key="elbow_plank_end"):
        if st.session_state.elbow_plank_start_time:
            st.session_state.elbow_plank_end_time = datetime.now()
            start_time = st.session_state.elbow_plank_start_time
            end_time = st.session_state.elbow_plank_end_time
            duration = (end_time - start_time).seconds
            st.write(f"Elbow Plank exercise ended at: {st.session_state.elbow_plank_end_time.strftime('%H:%M:%S')}")
            st.write(f"Total Duration: {duration} seconds")
        else:
            st.write("You need to start the Elbow Plank exercise first.")

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Forward Lunge Exercise</h4>
        </div>
        """, unsafe_allow_html=True)

    if 'forward_lunge_start_time' not in st.session_state:
        st.session_state.forward_lunge_start_time = None
        st.session_state.forward_lunge_end_time = None

    if st.button("Start Forward Lunge Exercise", key="forward_lunge_start"):
        st.session_state.forward_lunge_start_time = datetime.now()
        st.session_state.forward_lunge_end_time = None
        st.write(f"Forward Lunge exercise started at: {st.session_state.forward_lunge_start_time.strftime('%H:%M:%S')}")

    if st.button("End Forward Lunge Exercise", key="forward_lunge_end"):
        if st.session_state.forward_lunge_start_time:
            st.session_state.forward_lunge_end_time = datetime.now()
            start_time = st.session_state.forward_lunge_start_time
            end_time = st.session_state.forward_lunge_end_time
            duration = (end_time - start_time).seconds
            st.write(f"Forward Lunge exercise ended at: {st.session_state.forward_lunge_end_time.strftime('%H:%M:%S')}")
            st.write(f"Total Duration: {duration} seconds")
        else:
            st.write("You need to start the Forward Lunge exercise first.")

    st.markdown(
        """
        <div style="border: 2px solid #e0e0e0; padding: 20px; background-color: #f9f9f9; border-radius: 10px; margin-bottom: 20px;">
            <h4 style="font-size: 18px; font-weight: bold; color:#2a9187;">Reverse Lunge Exercise</h4>
        </div>
        """, unsafe_allow_html=True)

    if 'reverse_lunge_start_time' not in st.session_state:
        st.session_state.reverse_lunge_start_time = None
        st.session_state.reverse_lunge_end_time = None

    if st.button("Start Reverse Lunge Exercise", key="reverse_lunge_start"):
        st.session_state.reverse_lunge_start_time = datetime.now()
        st.session_state.reverse_lunge_end_time = None
        st.write(f"Reverse Lunge exercise started at: {st.session_state.reverse_lunge_start_time.strftime('%H:%M:%S')}")

    if st.button("End Reverse Lunge Exercise", key="reverse_lunge_end"):
        if st.session_state.reverse_lunge_start_time:
            st.session_state.reverse_lunge_end_time = datetime.now()
            start_time = st.session_state.reverse_lunge_start_time
            end_time = st.session_state.reverse_lunge_end_time
            duration = (end_time - start_time).seconds
            st.write(f"Reverse Lunge exercise ended at: {st.session_state.reverse_lunge_end_time.strftime('%H:%M:%S')}")
            st.write(f"Total Duration: {duration} seconds")
        else:
            st.write("You need to start the Reverse Lunge exercise first.")

if __name__ == "__main__":
    app()
