import streamlit as st

from imports import admin_password, admin_user, operator_password, operator_user
from storage import log_action

# Login page
def login_page():
    st.title("Login")
    col1, col2, col3 = st.columns([1, 2, 1])
    
    with col2:
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        
        if st.button("Login"):
            if username and password:
                entered_username = username.strip()
                allowed_credentials = {
                    admin_user.strip(): admin_password,
                    operator_user.strip(): operator_password,
                }

                expected_password = allowed_credentials.get(entered_username)
                if expected_password is not None and password == expected_password:
                    st.session_state.logged_in = True
                    st.session_state.username = entered_username
                    log_action(entered_username, "Login", "User logged in")
                    st.rerun()
                else:
                    st.error("Invalid username or password")
            else:
                st.error("Please enter username and password")