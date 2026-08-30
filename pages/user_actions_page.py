from pathlib import Path

import pandas as pd
import streamlit as st

from storage import LOG_FILE

LOG_COLUMNS = ["Timestamp", "Username", "Action", "Details"]
MANUAL_ACTIONS = {
    "Inventory Added",
    "Inventory Updated",
    "Inventory Deleted",
    "Invoice Submitted",
    "Invoice Updated",
    "Invoice Deleted",
    "Backup Restored",
}


def _is_manual_action(action: str) -> bool:
    return str(action).strip() in MANUAL_ACTIONS


def _load_logs() -> pd.DataFrame:
    if not Path(LOG_FILE).exists():
        return pd.DataFrame(columns=LOG_COLUMNS)

    try:
        logs_df = pd.read_excel(LOG_FILE)
    except Exception:
        return pd.DataFrame(columns=LOG_COLUMNS)

    for col in LOG_COLUMNS:
        if col not in logs_df.columns:
            logs_df[col] = ""
    logs_df = logs_df[LOG_COLUMNS]

    logs_df["Timestamp"] = pd.to_datetime(logs_df["Timestamp"], errors="coerce")
    logs_df["Username"] = logs_df["Username"].astype(str).str.strip()
    logs_df["Action"] = logs_df["Action"].astype(str).str.strip()
    logs_df["Details"] = logs_df["Details"].astype(str).str.strip()
    logs_df["Manual Change"] = logs_df["Action"].apply(_is_manual_action)
    return logs_df.sort_values("Timestamp", ascending=False, na_position="last").reset_index(drop=True)


def user_actions_page() -> None:
    st.title("User Actions")

    logs_df = _load_logs()
    if logs_df.empty:
        st.info("No user activity has been recorded yet.")
        return

    st.dataframe(
        logs_df,
        width="stretch",
        hide_index=True,
        column_config={
            "Timestamp": st.column_config.DatetimeColumn("Timestamp"),
            "Username": st.column_config.TextColumn("Username"),
            "Action": st.column_config.TextColumn("Action"),
            "Details": st.column_config.TextColumn("Details"),
            "Manual Change": st.column_config.CheckboxColumn("Manual Change", help="Manual changes are highlighted in red."),
        },
        use_container_width=True,
        height=620,
    )

    st.markdown(
        """
        <style>
        div[data-testid="stDataFrame"] tbody tr {
            color: #f4f4f4;
        }
        div[data-testid="stDataFrame"] tbody tr:nth-child(even) {
            background: rgba(255, 255, 255, 0.02);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    manual_rows = logs_df[logs_df["Manual Change"]].copy()
    if not manual_rows.empty:
        st.subheader("Manual updates")
        st.dataframe(
            manual_rows[["Timestamp", "Username", "Action", "Details"]],
            width="stretch",
            hide_index=True,
            use_container_width=True,
            height=320,
        )
        st.markdown(
            """
            <style>
            div[data-testid="stDataFrame"] tbody tr {
                background: rgba(255, 0, 0, 0.12);
                color: #ff8f8f;
                font-weight: 600;
            }
            </style>
            """,
            unsafe_allow_html=True,
        )
