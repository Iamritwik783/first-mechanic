import pandas as pd
import streamlit as st

from storage import read_sheet


def orders_page() -> None:
    st.title("Orders")

    try:
        orders_df = read_sheet("Invoices")
    except Exception as exc:
        st.error(f"Could not read orders data: {exc}")
        return

    if orders_df.empty:
        st.info("No orders available.")
        return

    summary_df = (
        orders_df.groupby("Invoice ID", as_index=False)
        .agg(
            {
                "Invoice Date": "first",
                "Customer Name": "first",
                "Invoice Total": "first",
                "Added At": "first",
                "Added By": "first",
            }
        )
        .sort_values("Added At", ascending=False)
    )

    st.subheader("Order Summary")
    selection = st.dataframe(
        summary_df,
        width="stretch",
        hide_index=True,
        key="order_summary_table",
        on_select="rerun",
        selection_mode="single-row",
    )

    selected_rows = selection.get("selection", {}).get("rows", []) if isinstance(selection, dict) else []
    if not selected_rows:
        st.info("Select an invoice in Order Summary to view it as an invoice.")
        return

    selected_idx = selected_rows[0]
    selected_invoice_id = summary_df.iloc[selected_idx]["Invoice ID"]
    invoice_df = orders_df[orders_df["Invoice ID"] == selected_invoice_id].copy()
    if invoice_df.empty:
        st.warning("Selected invoice could not be found.")
        return

    header = invoice_df.iloc[0]
    st.subheader(f"Invoice: {selected_invoice_id}")

    h1, h2 = st.columns(2)
    with h1:
        st.write(f"**Invoice Date:** {header['Invoice Date']}")
        st.write(f"**Customer Name:** {header['Customer Name']}")
        st.write(f"**Customer Phone:** {header['Customer Phone']}")
    with h2:
        st.write(f"**Added At:** {header['Added At']}")
        st.write(f"**Added By:** {header['Added By']}")

    line_items = invoice_df[
        [
            "Item",
            "Quantity",
            "Unit Price",
            "GST Rate (%)",
            "GST Amount",
            "Line Total",
        ]
    ].copy()
    st.write("**Items**")
    st.dataframe(line_items, width="stretch", hide_index=True)

    subtotal = float(header.get("Subtotal", 0))
    gst_amount = float(invoice_df["GST Amount"].sum())
    total = float(header.get("Invoice Total", subtotal + gst_amount))

    t1, t2, t3 = st.columns(3)
    t1.metric("Subtotal", f"{subtotal:.2f}")
    t2.metric("GST", f"{gst_amount:.2f}")
    t3.metric("Invoice Total", f"{total:.2f}")
