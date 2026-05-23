from pathlib import Path
from datetime import datetime, time

import pandas as pd
import streamlit as st

from storage import LOG_FILE, read_sheet


INVOICE_COLUMNS = [
    "Invoice ID",
    "Invoice Date",
    "Customer Name",
    "Customer Phone",
    "Item",
    "Item ID",
    "Quantity",
    "Unit Price",
    "Line Total",
    "Subtotal",
    "GST Rate (%)",
    "GST Amount",
    "Invoice Total",
    "Added At",
    "Added By",
]

INVENTORY_COLUMNS = [
    "Item ID",
    "Item Name",
    "Brand",
    "Quantity",
    "Price",
    "Reorder Quantity",
    "Last Updated Time",
    "Updated By",
]

LOG_COLUMNS = ["Timestamp", "Username", "Action", "Details"]


def _load_invoices() -> pd.DataFrame:
    invoices_df = read_sheet("Invoices", columns=INVOICE_COLUMNS)
    if invoices_df.empty:
        return invoices_df

    for col in ["Invoice ID", "Customer Name", "Item", "Item ID", "Added By"]:
        invoices_df[col] = invoices_df[col].astype(str).str.strip()

    for col in ["Quantity", "Unit Price", "Line Total", "Subtotal", "GST Amount", "Invoice Total"]:
        invoices_df[col] = pd.to_numeric(invoices_df[col], errors="coerce").fillna(0)

    invoices_df["Invoice Date"] = pd.to_datetime(invoices_df["Invoice Date"], errors="coerce")
    invoices_df["Added At"] = pd.to_datetime(invoices_df["Added At"], errors="coerce")
    return invoices_df


def _load_inventory() -> pd.DataFrame:
    inventory_df = read_sheet("Inventory", columns=INVENTORY_COLUMNS)
    if inventory_df.empty:
        return inventory_df

    for col in ["Item ID", "Item Name", "Brand", "Updated By"]:
        inventory_df[col] = inventory_df[col].astype(str).str.strip()

    inventory_df["Quantity"] = pd.to_numeric(inventory_df["Quantity"], errors="coerce").fillna(0)
    inventory_df["Reorder Quantity"] = pd.to_numeric(inventory_df["Reorder Quantity"], errors="coerce").fillna(0)
    inventory_df["Price"] = pd.to_numeric(inventory_df["Price"], errors="coerce").fillna(0)
    inventory_df["Last Updated Time"] = pd.to_datetime(inventory_df["Last Updated Time"], errors="coerce")
    return inventory_df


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
    return logs_df


def _build_invoice_level_df(invoices_df: pd.DataFrame) -> pd.DataFrame:
    if invoices_df.empty:
        return pd.DataFrame(
            columns=[
                "Invoice ID",
                "Invoice Date",
                "Added At",
                "Customer Name",
                "Invoice Total",
                "Effective Date",
            ]
        )

    invoice_level = (
        invoices_df.groupby("Invoice ID", as_index=False)
        .agg(
            {
                "Invoice Date": "first",
                "Added At": "first",
                "Customer Name": "first",
                "Invoice Total": "max",
            }
        )
    )
    invoice_level["Effective Date"] = invoice_level["Invoice Date"]
    missing_date_mask = invoice_level["Effective Date"].isna()
    invoice_level.loc[missing_date_mask, "Effective Date"] = invoice_level.loc[missing_date_mask, "Added At"]
    return invoice_level


def _extract_restock_logs(logs_df: pd.DataFrame) -> pd.DataFrame:
    if logs_df.empty:
        return pd.DataFrame(columns=["Timestamp", "Username", "Action", "Item ID", "Reason", "Details"])

    restock_mask = (
        (logs_df["Action"] == "Inventory Added")
        | (
            (logs_df["Action"] == "Inventory Updated")
            & logs_df["Details"].str.contains("Restock Inventory", case=False, na=False)
        )
    )
    restock_df = logs_df[restock_mask].copy()
    if restock_df.empty:
        return pd.DataFrame(columns=["Timestamp", "Username", "Action", "Item ID", "Reason", "Details"])

    restock_df["Item ID"] = restock_df["Details"].str.extract(r"Item ID:\s*([^,]+)")[0].fillna("").str.strip()
    restock_df["Reason"] = "Inventory Added"

    reason_match = restock_df["Details"].str.extract(r"Qty Change \([^)]*\):\s*(.*)$")[0]
    updated_mask = restock_df["Action"] == "Inventory Updated"
    restock_df.loc[updated_mask, "Reason"] = reason_match[updated_mask].fillna("Inventory Updated").str.strip()

    return restock_df[["Timestamp", "Username", "Action", "Item ID", "Reason", "Details"]].sort_values(
        "Timestamp", ascending=False
    )


def _combine_date_and_time(date_value, time_value: time) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(date_value, time_value))


def dashboard_page():
    st.title("Dashboard")

    invoices_df = _load_invoices()
    inventory_df = _load_inventory()
    logs_df = _load_logs()
    invoice_level = _build_invoice_level_df(invoices_df)

    st.subheader("Filters")
    col1, col2, col3, col4 = st.columns(4)

    default_start_date = pd.Timestamp.now().date()
    default_end_date = pd.Timestamp.now().date()

    if not invoice_level.empty and invoice_level["Effective Date"].notna().any():
        default_start_date = invoice_level["Effective Date"].min().date()
        default_end_date = invoice_level["Effective Date"].max().date()
    elif not logs_df.empty and logs_df["Timestamp"].notna().any():
        default_start_date = logs_df["Timestamp"].min().date()
        default_end_date = logs_df["Timestamp"].max().date()

    with col1:
        start_date = st.date_input("Start Date", value=default_start_date)
    with col2:
        start_time = st.time_input("Start Time", value=time(0, 0))
    with col3:
        end_date = st.date_input("End Date", value=default_end_date)
    with col4:
        end_time = st.time_input("End Time", value=time(23, 59))

    start_dt = _combine_date_and_time(start_date, start_time)
    end_dt = _combine_date_and_time(end_date, end_time)

    if start_dt > end_dt:
        st.error("Start date and time must be before end date and time.")
        return

    filtered_invoice_level = invoice_level.copy()
    if not filtered_invoice_level.empty:
        filtered_invoice_level = filtered_invoice_level.dropna(subset=["Effective Date"])
        filtered_invoice_level = filtered_invoice_level[
            (filtered_invoice_level["Effective Date"] >= start_dt)
            & (filtered_invoice_level["Effective Date"] <= end_dt)
        ]

    filtered_invoices_df = invoices_df.copy()
    if not filtered_invoice_level.empty and not filtered_invoices_df.empty:
        invoice_ids_in_range = set(filtered_invoice_level["Invoice ID"].astype(str).tolist())
        filtered_invoices_df = filtered_invoices_df[filtered_invoices_df["Invoice ID"].isin(invoice_ids_in_range)]
    else:
        filtered_invoices_df = pd.DataFrame(columns=invoices_df.columns)

    filtered_logs_df = logs_df.copy()
    if not filtered_logs_df.empty:
        filtered_logs_df = filtered_logs_df.dropna(subset=["Timestamp"])
        filtered_logs_df = filtered_logs_df[
            (filtered_logs_df["Timestamp"] >= start_dt) & (filtered_logs_df["Timestamp"] <= end_dt)
        ]

    if filtered_invoice_level.empty:
        total_invoices = 0
        total_revenue = 0.0
        avg_invoice_value = 0.0
        today_invoice_count = 0
        today_revenue = 0.0
        unique_customers = 0
    else:
        total_invoices = int(filtered_invoice_level["Invoice ID"].nunique())
        total_revenue = float(filtered_invoice_level["Invoice Total"].sum())
        avg_invoice_value = total_revenue / total_invoices if total_invoices else 0.0
        unique_customers = int(
            filtered_invoice_level["Customer Name"].astype(str).str.strip().replace("", pd.NA).dropna().nunique()
        )

        today = pd.Timestamp.now().normalize()
        today_mask = filtered_invoice_level["Effective Date"].dt.normalize() == today
        today_invoice_count = int(today_mask.sum())
        today_revenue = float(filtered_invoice_level.loc[today_mask, "Invoice Total"].sum())

    if inventory_df.empty:
        reorder_count = 0
        stock_value = 0.0
    else:
        reorder_count = int((inventory_df["Quantity"] <= inventory_df["Reorder Quantity"]).sum())
        stock_value = float((inventory_df["Quantity"] * inventory_df["Price"]).sum())

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Invoices", f"{total_invoices}")
    m2.metric("Total Revenue", f"{total_revenue:.2f}")
    m3.metric("Avg Invoice Value", f"{avg_invoice_value:.2f}")
    m4.metric("Unique Customers", f"{unique_customers}")

    n1, n2, n3, n4 = st.columns(4)
    n1.metric("Invoices Today", f"{today_invoice_count}")
    n2.metric("Revenue Today", f"{today_revenue:.2f}")
    n3.metric("Items To Reorder", f"{reorder_count}")
    n4.metric("Current Stock Value", f"{stock_value:.2f}")

    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Most Sold Items")
        if filtered_invoices_df.empty:
            st.info("No invoice data available yet.")
        else:
            item_sales = (
                filtered_invoices_df.groupby(["Item ID", "Item"], as_index=False)
                .agg({"Quantity": "sum", "Line Total": "sum"})
                .sort_values(["Quantity", "Line Total"], ascending=[False, False])
            )
            item_sales = item_sales.rename(columns={"Quantity": "Total Sold Qty", "Line Total": "Total Sales"})
            st.bar_chart(
                item_sales.head(10).set_index("Item")["Total Sold Qty"],
                height=300,
                width="stretch",
            )
            st.dataframe(item_sales.head(10), hide_index=True, width="stretch")

    with c2:
        st.subheader("Reorder Items")
        if inventory_df.empty:
            st.info("No inventory data available yet.")
        else:
            reorder_df = inventory_df[inventory_df["Quantity"] <= inventory_df["Reorder Quantity"]].copy()
            reorder_df = reorder_df.sort_values(["Quantity", "Reorder Quantity"], ascending=[True, True])
            if reorder_df.empty:
                st.success("No items currently need reorder.")
            else:
                display_cols = ["Item ID", "Item Name", "Brand", "Quantity", "Reorder Quantity", "Updated By"]
                st.dataframe(reorder_df[display_cols], hide_index=True, width="stretch")

    st.subheader("Invoice Generated Daily")
    if filtered_invoice_level.empty:
        st.info("No invoice data available for daily trend.")
    else:
        dated_invoices = filtered_invoice_level.dropna(subset=["Effective Date"]).copy()
        dated_invoices["Date"] = dated_invoices["Effective Date"].dt.date
        daily_df = (
            dated_invoices.groupby("Date", as_index=False)
            .agg(
                {
                    "Invoice ID": "count",
                    "Invoice Total": "sum",
                }
            )
            .rename(columns={"Invoice ID": "Invoices", "Invoice Total": "Revenue"})
            .sort_values("Date")
        )
        if daily_df.empty:
            st.info("No valid invoice dates found.")
        else:
            daily_df["Date"] = pd.to_datetime(daily_df["Date"])
            chart_df = daily_df.set_index("Date")[["Invoices", "Revenue"]]
            st.line_chart(chart_df, width="stretch", height=320)
            st.dataframe(daily_df, hide_index=True, width="stretch")

    # st.subheader("Log Analytics")
    # if filtered_logs_df.empty:
    #     st.info("No user activity logs available yet.")
    # else:
    #     l1, l2 = st.columns(2)

    #     with l1:
    #         action_counts = filtered_logs_df["Action"].value_counts().rename_axis("Action").reset_index(name="Count")
    #         st.dataframe(action_counts, hide_index=True, width="stretch")

    #     with l2:
    #         dated_logs = filtered_logs_df.dropna(subset=["Timestamp"]).copy()
    #         dated_logs["Date"] = dated_logs["Timestamp"].dt.date
    #         daily_logs = (
    #             dated_logs.groupby("Date", as_index=False)
    #             .size()
    #             .rename(columns={"size": "Actions"})
    #             .sort_values("Date")
    #         )
    #         if daily_logs.empty:
    #             st.info("No valid log timestamps available.")
    #         else:
    #             daily_logs["Date"] = pd.to_datetime(daily_logs["Date"])
    #             st.bar_chart(daily_logs.set_index("Date")["Actions"], width="stretch", height=250)

    st.subheader("Restock Updates")
    restock_df = _extract_restock_logs(filtered_logs_df)
    if restock_df.empty:
        st.info("No restock updates logged yet.")
    else:
        recent_restock = restock_df.head(20).copy()
        recent_restock["Timestamp"] = recent_restock["Timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
        st.dataframe(recent_restock, hide_index=True, width="stretch")
