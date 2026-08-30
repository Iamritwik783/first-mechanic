import streamlit as st
from imports import *
from storage import log_action

from pages.login_page import login_page
from pages.invoice_page import invoice_page
from pages.inventory_page import inventory_page
from pages.dashboard_page import dashboard_page
from pages.orders_page import orders_page
from pages.user_actions_page import user_actions_page
from pages.backup_restore_page import backup_restore_page

st.set_page_config(
    page_title=company,
    page_icon=None,
    layout="wide",
    initial_sidebar_state="expanded"
    )

# Hide auto-generated page navigation; style sidebar nav links
st.markdown("""
    <style>
        [data-testid="stSidebarNav"] { display: none; }
        .nav-link {
            display: block;
            padding: 0.45rem 0.5rem;
            font-size: 1rem;
            text-decoration: none;
            color: inherit;
            border-radius: 0.375rem;
        }
        .nav-link:hover {
            background-color: rgba(255,255,255,0.08);
            text-decoration: none;
            color: inherit;
        }
        .nav-link.active {
            font-weight: 700;
            background-color: rgba(255,255,255,0.12);
        }
    </style>
""", unsafe_allow_html=True)

# Check login state
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    login_page()
else:
    if "page" not in st.session_state:
        st.session_state.page = "Invoice Page"

    with st.sidebar:
        st.title(company)
        st.markdown("")

        nav_items = ["Invoice Page", "Orders", "Inventory", "Dashboard", "User Actions", "Backup / Restore"]
        for item in nav_items:
            kind = "primary" if st.session_state.page == item else "secondary"
            if st.button(item, key=f"nav_{item}", width="stretch", type=kind):
                st.session_state.page = item
                st.rerun()

        st.divider()
        username = st.session_state.get("username", "User")
        st.write(f"🫡 Hi, **{username}**")
        if st.button("Logout", width="stretch"):
            log_action(username, "Logout", "User logged out")
            st.session_state.logged_in = False
            st.rerun()

    if st.session_state.page == "Invoice Page":
        invoice_page()
    elif st.session_state.page == "Orders":
        orders_page()
    elif st.session_state.page == "Inventory":
        inventory_page()
    elif st.session_state.page == "Dashboard":
        dashboard_page()
    elif st.session_state.page == "User Actions":
        user_actions_page()
    elif st.session_state.page == "Backup / Restore":
        backup_restore_page()


