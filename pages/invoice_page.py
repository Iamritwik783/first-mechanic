from datetime import datetime

import pandas as pd
import streamlit as st

from storage import append_to_sheet, log_action, read_sheet, write_sheet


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

EDITOR_COLUMNS = ["Item", "Item ID", "Quantity", "Unit Price", "GST Rate (%)"]


def _load_inventory() -> pd.DataFrame:
    inv_df = read_sheet("Inventory", columns=INVENTORY_COLUMNS)
    inv_df = inv_df[inv_df["Item Name"].astype(str).str.strip() != ""].copy()
    inv_df["Quantity"] = pd.to_numeric(inv_df["Quantity"], errors="coerce").fillna(0).astype(int)
    inv_df["Price"] = pd.to_numeric(inv_df["Price"], errors="coerce").fillna(0.0)
    return inv_df


def _init_invoice_state(item_options: list[str]) -> None:
    if "invoice_items_editor" not in st.session_state:
        default_item = ""
        st.session_state.invoice_items_editor = pd.DataFrame(
            [
                {
                    "Item": default_item,
                    "Item ID": "",
                    "Quantity": 1,
                    "Unit Price": 0.0,
                    "GST Rate (%)": 18.0,
                }
            ]
        )
    else:
        if "Item" not in st.session_state.invoice_items_editor.columns:
            st.session_state.invoice_items_editor["Item"] = ""
        if "Item ID" not in st.session_state.invoice_items_editor.columns:
            st.session_state.invoice_items_editor["Item ID"] = ""
        if "Quantity" not in st.session_state.invoice_items_editor.columns:
            st.session_state.invoice_items_editor["Quantity"] = 1
        if "Unit Price" not in st.session_state.invoice_items_editor.columns:
            st.session_state.invoice_items_editor["Unit Price"] = 0.0
        if "GST Rate (%)" not in st.session_state.invoice_items_editor.columns:
            st.session_state.invoice_items_editor["GST Rate (%)"] = 18.0

    st.session_state.invoice_items_editor = st.session_state.invoice_items_editor[EDITOR_COLUMNS]


def invoice_page():
    st.title("Invoice Page")

    # Load inventory fresh every render
    inv_df = _load_inventory()
    inv_df["Item Name"] = inv_df["Item Name"].astype(str).str.strip()
    inv_df["Brand"] = inv_df["Brand"].astype(str).str.strip()
    inv_df["Item ID"] = inv_df["Item ID"].astype(str).str.strip()
    inv_df["Item Display"] = inv_df["Item Name"] + " - " + inv_df["Brand"]
    item_options = inv_df["Item Display"].tolist()
    selectable_items = [""] + item_options
    inv_price_map = dict(zip(inv_df["Item Display"], inv_df["Price"]))
    inv_stock_map = dict(zip(inv_df["Item Display"], inv_df["Quantity"]))
    inv_item_id_map = dict(zip(inv_df["Item Display"], inv_df["Item ID"]))
    inv_item_name_map = dict(zip(inv_df["Item Display"], inv_df["Item Name"]))

    if not item_options:
        st.warning("No inventory items found. Please add items to inventory before creating an invoice.")
        return

    _init_invoice_state(item_options)

    # Auto-fill fields from inventory when Item is selected
    editor_df = st.session_state.invoice_items_editor.copy()
    changed = False
    for idx, row in editor_df.iterrows():
        selected_item = str(row.get("Item", "")).strip()
        if selected_item and selected_item in inv_price_map:
            item_id = str(inv_item_id_map.get(selected_item, ""))
            if str(row.get("Item ID", "")) != item_id:
                editor_df.at[idx, "Item ID"] = item_id
                changed = True

            current_qty = pd.to_numeric(row.get("Quantity", 0), errors="coerce")
            if pd.isna(current_qty) or current_qty <= 0:
                editor_df.at[idx, "Quantity"] = 1
                changed = True

            current_gst = pd.to_numeric(row.get("GST Rate (%)", 0), errors="coerce")
            if pd.isna(current_gst) or current_gst <= 0:
                editor_df.at[idx, "GST Rate (%)"] = 18.0
                changed = True

            current_price = pd.to_numeric(row.get("Unit Price", 0), errors="coerce")
            if pd.isna(current_price) or current_price == 0.0:
                editor_df.at[idx, "Unit Price"] = inv_price_map[selected_item]
                changed = True
        else:
            if str(row.get("Item ID", "")) != "":
                editor_df.at[idx, "Item ID"] = ""
                changed = True
    if changed:
        st.session_state.invoice_items_editor = editor_df[EDITOR_COLUMNS]

    c1, c2 = st.columns(2)
    with c1:
        invoice_id = st.text_input("Invoice ID", placeholder="INV-1001")
        customer_name = st.text_input("Customer Name")
    with c2:
        invoice_date = st.date_input("Invoice Date")
        customer_phone = st.text_input("Customer Phone")

    st.subheader("Items")
    items_df = st.data_editor(
        st.session_state.invoice_items_editor[EDITOR_COLUMNS],
        key="invoice_items_table",
        width="stretch",
        num_rows="dynamic",
        column_config={
            "Item": st.column_config.SelectboxColumn(
                "Item Name - Brand", options=selectable_items, required=True
            ),
            "Item ID": st.column_config.TextColumn("Item ID", disabled=True),
            "Quantity": st.column_config.NumberColumn("Quantity", min_value=1, step=1, format="%d"),
            "Unit Price": st.column_config.NumberColumn("Unit Price", min_value=0.0, step=0.01, format="%.2f"),
            "GST Rate (%)": st.column_config.NumberColumn("GST Rate (%)", min_value=0.0, max_value=100.0, step=0.1, format="%.1f"),
        },
    )

    submit = st.button("Submit Invoice", width="stretch")

    # Apply immediate auto-population after table edits (selection changes happen here).
    post_edit_df = items_df[EDITOR_COLUMNS].copy()
    post_changed = False
    for idx, row in post_edit_df.iterrows():
        selected_item = str(row.get("Item", "")).strip()
        if selected_item and selected_item in inv_price_map:
            expected_item_id = str(inv_item_id_map.get(selected_item, ""))
            if str(row.get("Item ID", "")) != expected_item_id:
                post_edit_df.at[idx, "Item ID"] = expected_item_id
                post_changed = True

            qty_value = pd.to_numeric(row.get("Quantity", 0), errors="coerce")
            if pd.isna(qty_value) or qty_value <= 0:
                post_edit_df.at[idx, "Quantity"] = 1
                post_changed = True

            gst_value = pd.to_numeric(row.get("GST Rate (%)", 0), errors="coerce")
            if pd.isna(gst_value) or gst_value <= 0:
                post_edit_df.at[idx, "GST Rate (%)"] = 18.0
                post_changed = True

            price_value = pd.to_numeric(row.get("Unit Price", 0), errors="coerce")
            if pd.isna(price_value) or price_value == 0.0:
                post_edit_df.at[idx, "Unit Price"] = float(inv_price_map[selected_item])
                post_changed = True
        else:
            if str(row.get("Item ID", "")) != "":
                post_edit_df.at[idx, "Item ID"] = ""
                post_changed = True

    st.session_state.invoice_items_editor = post_edit_df
    if post_changed:
        st.rerun()

    preview_df = items_df.copy()
    if not preview_df.empty:
        preview_df["Quantity"] = pd.to_numeric(preview_df["Quantity"], errors="coerce").fillna(0)
        preview_df["Unit Price"] = pd.to_numeric(preview_df["Unit Price"], errors="coerce").fillna(0.0)
        preview_df["GST Rate (%)"] = pd.to_numeric(preview_df["GST Rate (%)"], errors="coerce").fillna(0.0)
        preview_df["Line Total"] = preview_df["Quantity"] * preview_df["Unit Price"]
        preview_df["GST Amount"] = preview_df["Line Total"] * (preview_df["GST Rate (%)"] / 100)
        subtotal = float(preview_df["Line Total"].sum())
        gst_amount = float(preview_df["GST Amount"].sum())
        grand_total = subtotal + gst_amount
        p1, p2, p3 = st.columns(3)
        p1.metric("Subtotal", f"{subtotal:.2f}")
        p2.metric("GST", f"{gst_amount:.2f}")
        p3.metric("Current Invoice Total", f"{grand_total:.2f}")

    if submit:
        clean_df = items_df.copy()
        clean_df["Item ID"] = clean_df["Item ID"].astype(str).str.strip()
        clean_df["Item"] = clean_df["Item"].astype(str).str.strip()
        clean_df["Quantity"] = pd.to_numeric(clean_df["Quantity"], errors="coerce")
        clean_df["Unit Price"] = pd.to_numeric(clean_df["Unit Price"], errors="coerce")
        clean_df["GST Rate (%)"] = pd.to_numeric(clean_df["GST Rate (%)"], errors="coerce")

        valid_rows = clean_df[
            (clean_df["Item ID"] != "")
            &
            (clean_df["Item"] != "")
            & (clean_df["Item"] != "None")
            & (clean_df["Quantity"].fillna(0) > 0)
            & (clean_df["Unit Price"].fillna(-1) >= 0)
            & (clean_df["GST Rate (%)"].fillna(-1) >= 0)
            & (clean_df["GST Rate (%)"].fillna(101) <= 100)
        ].copy()

        if not invoice_id.strip():
            st.error("Invoice ID is required.")
            return

        # Prevent reuse of an invoice number that already exists in records.
        normalized_invoice_id = invoice_id.strip()
        existing_invoices_df = read_sheet("Invoices", columns=INVOICE_COLUMNS)
        existing_invoice_ids = set(
            existing_invoices_df["Invoice ID"].astype(str).str.strip().tolist()
        )
        if normalized_invoice_id in existing_invoice_ids:
            st.error(f"Invoice ID '{normalized_invoice_id}' already exists. Please use a new Invoice ID.")
            return

        if not customer_name.strip():
            st.error("Customer Name is required.")
            return
        if valid_rows.empty:
            st.error("Add at least one valid item with quantity > 0.")
            return

        valid_rows["Item Display"] = valid_rows["Item"]
        valid_rows["Item"] = valid_rows["Item Display"].map(inv_item_name_map).fillna("")

        # Validate that all items exist in inventory
        unknown_items = [i for i in valid_rows["Item Display"] if i not in inv_stock_map]
        if unknown_items:
            st.error(f"The following items are not in inventory: {', '.join(unknown_items)}")
            return

        # Aggregate quantities per item (user may add same item in multiple rows)
        qty_needed = valid_rows.groupby("Item Display")["Quantity"].sum()

        # Stock validation
        stock_errors = []
        for item_display, needed in qty_needed.items():
            available = inv_stock_map.get(item_display, 0)
            if needed > available:
                stock_errors.append(
                    f"**{item_display}**: requested {int(needed)}, available {available}"
                )
        if stock_errors:
            st.error("Insufficient stock for the following items:\n" + "\n".join(stock_errors))
            return

        valid_rows["Line Total"] = valid_rows["Quantity"] * valid_rows["Unit Price"]
        valid_rows["GST Amount"] = valid_rows["Line Total"] * (valid_rows["GST Rate (%)"] / 100)
        subtotal = float(valid_rows["Line Total"].sum())
        gst_amount = float(valid_rows["GST Amount"].sum())
        invoice_total = subtotal + gst_amount
        added_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        added_by = st.session_state.get("username", "Unknown")

        invoice_records = pd.DataFrame(
            {
                "Invoice ID": [normalized_invoice_id] * len(valid_rows),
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
                "Added At": [added_at] * len(valid_rows),
                "Added By": [added_by] * len(valid_rows),
            }
        )

        try:
            append_to_sheet("Invoices", invoice_records, columns=INVOICE_COLUMNS)
            log_action(
                added_by,
                "Invoice Submitted",
                f"Invoice ID: {normalized_invoice_id}, Items: {len(valid_rows)}, Total: {invoice_total:.2f}",
            )
        except Exception as exc:
            st.error(f"Could not save invoice to Excel: {exc}")
            return

        # Deduct quantities from inventory
        updated_inv = inv_df.copy()
        now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for item_display, qty_sold in qty_needed.items():
            mask = updated_inv["Item Display"] == item_display
            updated_inv.loc[mask, "Quantity"] = (updated_inv.loc[mask, "Quantity"] - int(qty_sold)).clip(lower=0)
            updated_inv.loc[mask, "Last Updated Time"] = now_text
            updated_inv.loc[mask, "Updated By"] = added_by
        updated_inv = updated_inv[INVENTORY_COLUMNS]
        write_sheet("Inventory", updated_inv)
        log_action(added_by, "Inventory Updated (Invoice)", f"Invoice ID: {normalized_invoice_id}, quantities deducted")

        st.success("Invoice submitted! Inventory quantities updated.")

        default_item = ""
        st.session_state.invoice_items_editor = pd.DataFrame(
            [
                {
                    "Item": default_item,
                    "Item ID": "",
                    "Quantity": 1,
                    "Unit Price": 0.0,
                    "GST Rate (%)": 18.0,
                }
            ]
        )[EDITOR_COLUMNS]


    