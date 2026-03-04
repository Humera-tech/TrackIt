import streamlit as st

def app():
    st.markdown("""
        <div>
            <h1 style='background: linear-gradient(to right, #09ebd0, #49075e); -webkit-background-clip: text; -webkit-text-fill-color: transparent'>Dashboard</h1>
        </div>
    """, unsafe_allow_html=True)
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.date_input("Start Date:")
        st.date_input("End Date:")
    
    with col2:
        st.selectbox("Time Frame", ["Daily", "Weekly", "Monthly", "Quarterly"])
        st.selectbox("Chart Type", ["Area", "Bar"])

if __name__ == "_main_":
    app()