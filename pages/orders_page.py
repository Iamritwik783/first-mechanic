import pandas as pd
import streamlit as st

from imports import admin_user
from storage import log_action, read_sheet, write_sheet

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
    "Item ID", "Item Name", "Brand", "Quantity", "Price",
    "Reorder Quantity", "Last Updated Time", "Updated By",
]


def _is_admin_user(username: str | None = None) -> bool:
    current_user = (username or st.session_state.get("username", "") or "").strip()
    return bool(current_user) and current_user == admin_user.strip()


def _get_inventory_adjustments(old_item_quantities: dict[str, int], new_item_quantities: dict[str, int]) -> dict[str, int]:
    item_ids = set(old_item_quantities) | set(new_item_quantities)
    adjustments: dict[str, int] = {}
    for item_id in item_ids:
        old_qty = int(old_item_quantities.get(item_id, 0))
        new_qty = int(new_item_quantities.get(item_id, 0))
        delta = new_qty - old_qty
        if delta != 0:
            adjustments[item_id] = delta
    return adjustments


def _get_invoice_delete_stock_delta(invoice_quantities: dict[str, int]) -> dict[str, int]:
    return {str(item_id): int(quantity) for item_id, quantity in invoice_quantities.items() if int(quantity) > 0}


def _restore_deleted_invoice_stock(
    inventory_df: pd.DataFrame,
    invoice_df: pd.DataFrame,
    current_user: str,
) -> pd.DataFrame:
    restored_quantities: dict[str, int] = {}

    for _, row in invoice_df.iterrows():
        item_id = str(row.get("Item ID", "") or "").strip()
        item_name = str(row.get("Item", "") or "").strip()
        quantity = int(pd.to_numeric(row.get("Quantity", 0), errors="coerce") or 0)
        if quantity <= 0:
            continue

        key = item_id or item_name
        if not key:
            continue
        restored_quantities[key] = restored_quantities.get(key, 0) + quantity

    updated_inventory = inventory_df.copy()
    for key, quantity in restored_quantities.items():
        item_id_mask = updated_inventory["Item ID"].astype(str).str.strip() == key
        item_name_mask = updated_inventory["Item Name"].astype(str).str.strip() == key
        match_mask = item_id_mask | item_name_mask
        if not match_mask.any():
            continue

        updated_inventory.loc[match_mask, "Quantity"] = (
            pd.to_numeric(updated_inventory.loc[match_mask, "Quantity"], errors="coerce").fillna(0).astype(int) + quantity
        )
        updated_inventory.loc[match_mask, "Last Updated Time"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
        updated_inventory.loc[match_mask, "Updated By"] = current_user

    return updated_inventory


def _safe_selected_invoice_id(summary_df: pd.DataFrame, selected_rows: list[int]) -> str | None:
    if summary_df.empty or not selected_rows:
        return None

    selected_idx = int(selected_rows[0])
    if selected_idx < 0 or selected_idx >= len(summary_df):
        return None

    return str(summary_df.iloc[selected_idx]["Invoice ID"])


@st.dialog("Delete Invoice")
def _delete_invoice_dialog(invoice_id: str, current_user: str) -> None:
    all_invoices = read_sheet("Invoices", columns=INVOICE_COLUMNS)
    invoice_df = all_invoices[all_invoices["Invoice ID"].astype(str).str.strip() == invoice_id].copy()
    if invoice_df.empty:
        st.warning("Selected invoice could not be found for deletion.")
        return

    st.warning(f"This will permanently delete invoice {invoice_id} and restore the sold stock to inventory.")

    delete_reason_options = [
        "Incorrect Invoice Entry",
        "Customer Cancelled Order",
        "Duplicate Invoice",
        "Manual Correction",
        "Others",
    ]

    delete_reason = st.selectbox("Reason for Deletion", delete_reason_options)
    delete_reason_detail = ""
    if delete_reason == "Others":
        delete_reason_detail = st.text_input("Please specify reason")

    confirm = st.checkbox("I understand this action cannot be undone.")
    if not confirm:
        return

    if delete_reason == "Others" and not delete_reason_detail.strip():
        st.error("Please specify the reason for deletion.")
        return

    inventory_df = read_sheet("Inventory", columns=INVENTORY_COLUMNS)
    if inventory_df.empty:
        st.error("Inventory data is empty. Cannot restore stock while deleting the invoice.")
        return

    deleted_quantities = invoice_df.groupby("Item ID")["Quantity"].sum().astype(int).to_dict()
    restored_inventory = _restore_deleted_invoice_stock(inventory_df, invoice_df, current_user)
    final_invoices = all_invoices[all_invoices["Invoice ID"].astype(str).str.strip() != invoice_id].copy()
    write_sheet("Invoices", final_invoices)
    write_sheet("Inventory", restored_inventory)

    full_reason = delete_reason_detail if delete_reason == "Others" else delete_reason
    log_action(
        current_user,
        "Invoice Deleted",
        f"Invoice ID: {invoice_id}, Reason: {full_reason}, Restored stock for {sum(deleted_quantities.values())} units",
    )
    st.success(f"Invoice {invoice_id} deleted successfully and stock restored.")
    st.rerun()


@st.dialog("Edit Invoice")
def _edit_invoice_dialog(invoice_id: str, current_user: str) -> None:
    all_invoices = read_sheet("Invoices", columns=INVOICE_COLUMNS)
    invoice_df = all_invoices[all_invoices["Invoice ID"].astype(str).str.strip() == invoice_id].copy()
    if invoice_df.empty:
        st.warning("Selected invoice could not be found for editing.")
        return

    invoice_header = invoice_df.iloc[0].to_dict()
    invoice_date_value = pd.to_datetime(invoice_header.get("Invoice Date", ""), errors="coerce")
    default_date = invoice_date_value.date() if not pd.isna(invoice_date_value) else pd.Timestamp.now().date()

    with st.form("edit_invoice_form"):
        customer_name = st.text_input("Customer Name", value=str(invoice_header.get("Customer Name", "")))
        customer_phone = st.text_input("Customer Phone", value=str(invoice_header.get("Customer Phone", "")))
        invoice_date = st.date_input("Invoice Date", value=default_date)

        editable_df = invoice_df[
            ["Item", "Item ID", "Quantity", "Unit Price", "GST Rate (%)"]
        ].copy()
        editable_df.columns = ["Item", "Item ID", "Quantity", "Unit Price", "GST Rate (%)"]
        edited_rows = st.data_editor(
            editable_df,
            hide_index=True,
            width="stretch",
            num_rows="dynamic",
            column_config={
                "Item": st.column_config.TextColumn("Item"),
                "Item ID": st.column_config.TextColumn("Item ID", disabled=True),
                "Quantity": st.column_config.NumberColumn("Quantity", min_value=1, step=1, format="%d"),
                "Unit Price": st.column_config.NumberColumn("Unit Price", min_value=0.0, step=0.01, format="%.2f"),
                "GST Rate (%)": st.column_config.NumberColumn("GST Rate (%)", min_value=0.0, max_value=100.0, step=0.1, format="%.1f"),
            },
        )

        submitted = st.form_submit_button("Save Invoice Changes", type="primary", width="stretch")

    if not submitted:
        return

    clean_df = edited_rows.copy()
    clean_df["Item"] = clean_df["Item"].astype(str).str.strip()
    clean_df["Item ID"] = clean_df["Item ID"].astype(str).str.strip()
    clean_df["Quantity"] = pd.to_numeric(clean_df["Quantity"], errors="coerce").fillna(0)
    clean_df["Unit Price"] = pd.to_numeric(clean_df["Unit Price"], errors="coerce").fillna(0.0)
    clean_df["GST Rate (%)"] = pd.to_numeric(clean_df["GST Rate (%)"], errors="coerce").fillna(0.0)

    valid_rows = clean_df[
        (clean_df["Item"] != "")
        & (clean_df["Item ID"] != "")
        & (clean_df["Quantity"] > 0)
        & (clean_df["Unit Price"] >= 0)
        & (clean_df["GST Rate (%)"] >= 0)
        & (clean_df["GST Rate (%)"] <= 100)
    ].copy()

    if not customer_name.strip():
        st.error("Customer Name is required.")
        return
    if valid_rows.empty:
        st.error("Add at least one valid item with quantity greater than zero.")
        return

    inventory_df = read_sheet("Inventory", columns=INVENTORY_COLUMNS)
    if inventory_df.empty:
        st.error("Inventory is empty. Please add inventory items before editing invoices.")
        return

    inventory_ids = inventory_df["Item ID"].astype(str).str.strip().tolist()
    missing_item_ids = sorted(set(valid_rows["Item ID"].tolist()) - set(inventory_ids))
    if missing_item_ids:
        st.error(f"The following item IDs are no longer available in inventory: {', '.join(missing_item_ids)}")
        return

    old_qty_by_item_id = invoice_df.groupby("Item ID")["Quantity"].sum().astype(int).to_dict()
    new_qty_by_item_id = valid_rows.groupby("Item ID")["Quantity"].sum().astype(int).to_dict()

    for item_id, delta in _get_inventory_adjustments(old_qty_by_item_id, new_qty_by_item_id).items():
        inventory_mask = inventory_df["Item ID"].astype(str).str.strip() == str(item_id)
        if not inventory_mask.any():
            continue
        inventory_df.loc[inventory_mask, "Quantity"] = (
            pd.to_numeric(inventory_df.loc[inventory_mask, "Quantity"], errors="coerce").fillna(0).astype(int) - delta
        ).clip(lower=0)
        inventory_df.loc[inventory_mask, "Last Updated Time"] = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
        inventory_df.loc[inventory_mask, "Updated By"] = current_user

    valid_rows["Line Total"] = valid_rows["Quantity"] * valid_rows["Unit Price"]
    valid_rows["GST Amount"] = valid_rows["Line Total"] * (valid_rows["GST Rate (%)"] / 100)
    subtotal = float(valid_rows["Line Total"].sum())
    gst_amount = float(valid_rows["GST Amount"].sum())
    invoice_total = subtotal + gst_amount

    updated_records = pd.DataFrame(
        {
            "Invoice ID": [invoice_id] * len(valid_rows),
            "Invoice Date": [str(invoice_date)] * len(valid_rows),
            "Customer Name": [customer_name.strip()] * len(valid_rows),
            "Customer Phone": [customer_phone.strip()] * len(valid_rows),
            "Item": valid_rows["Item"].tolist(),
            "Item ID": valid_rows["Item ID"].tolist(),
            "Quantity": valid_rows["Quantity"].astype(int).tolist(),
            "Unit Price": valid_rows["Unit Price"].astype(float).tolist(),
            "Line Total": valid_rows["Line Total"].astype(float).tolist(),
            "Subtotal": [subtotal] * len(valid_rows),
            "GST Rate (%)": valid_rows["GST Rate (%)"].astype(float).tolist(),
            "GST Amount": valid_rows["GST Amount"].astype(float).tolist(),
            "Invoice Total": [invoice_total] * len(valid_rows),
            "Added At": [invoice_header.get("Added At", pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"))] * len(valid_rows),
            "Added By": [invoice_header.get("Added By", current_user)] * len(valid_rows),
        },
        columns=INVOICE_COLUMNS,
    )

    remaining_invoices = all_invoices[all_invoices["Invoice ID"].astype(str).str.strip() != invoice_id].copy()
    final_invoices = pd.concat([remaining_invoices, updated_records], ignore_index=True)
    write_sheet("Invoices", final_invoices)
    write_sheet("Inventory", inventory_df)

    log_action(current_user, "Invoice Updated", f"Invoice ID: {invoice_id}, Total: {invoice_total:.2f}")
    st.success(f"Invoice {invoice_id} updated successfully.")
    st.rerun()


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

    selected_invoice_id = _safe_selected_invoice_id(summary_df, selected_rows)
    if not selected_invoice_id:
        st.info("The selected invoice no longer exists. Please choose another row.")
        return

    invoice_df = orders_df[orders_df["Invoice ID"] == selected_invoice_id].copy()
    if invoice_df.empty:
        st.warning("Selected invoice could not be found.")
        return

    header = invoice_df.iloc[0]
    st.subheader(f"Invoice: {selected_invoice_id}")

    if _is_admin_user(st.session_state.get("username")):
        edit_col, delete_col = st.columns(2)
        with edit_col:
            if st.button("Edit Invoice", type="primary", width="stretch"):
                _edit_invoice_dialog(selected_invoice_id, st.session_state.get("username", "Unknown"))
        with delete_col:
            if st.button("Delete Invoice", type="secondary", width="stretch"):
                _delete_invoice_dialog(selected_invoice_id, st.session_state.get("username", "Unknown"))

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
