from datetime import datetime
import re

import pandas as pd
import streamlit as st

from storage import log_action, read_sheet, write_sheet


def _next_item_id(inventory_df: pd.DataFrame) -> str:
    max_num = 0
    if "Item ID" in inventory_df.columns:
        for value in inventory_df["Item ID"].astype(str):
            match = re.search(r"(\d+)$", value.strip())
            if match:
                max_num = max(max_num, int(match.group(1)))
    return f"ITEM-{max_num + 1:04d}"


def _fill_missing_item_ids(inventory_df: pd.DataFrame) -> pd.DataFrame:
    updated_df = inventory_df.copy()
    missing_mask = updated_df["Item ID"].isna() | (updated_df["Item ID"].astype(str).str.strip() == "")
    missing_count = int(missing_mask.sum())

    for _ in range(missing_count):
        next_id = _next_item_id(updated_df)
        first_missing_index = updated_df[missing_mask].index[0]
        updated_df.at[first_missing_index, "Item ID"] = next_id
        missing_mask = updated_df["Item ID"].isna() | (updated_df["Item ID"].astype(str).str.strip() == "")

    return updated_df


@st.dialog("Add Inventory Item")
def _add_inventory_dialog(current_user: str) -> None:
    next_item_id = _next_item_id(st.session_state.inventory_df)

    with st.form("add_inventory_item_form"):
        st.text_input("Item ID", value=next_item_id, disabled=True)
        item_name = st.text_input("Item Name")
        brand = st.text_input("Brand")
        c1, c2, c3 = st.columns(3)
        with c1:
            quantity = st.number_input("Quantity", min_value=0, step=1, value=0)
        with c2:
            price = st.number_input("Price", min_value=0.0, step=0.01, value=0.0, format="%.2f")
        with c3:
            reorder_quantity = st.number_input("Reorder Quantity", min_value=0, step=1, value=0)

        submitted = st.form_submit_button("Add Item", width="stretch")

    if not submitted:
        return

    if not item_name.strip():
        st.error("Item Name is required.")
        return
    if not brand.strip():
        st.error("Brand is required.")
        return

    new_row = pd.DataFrame(
        [
            {
                "Item ID": next_item_id,
                "Item Name": item_name.strip(),
                "Brand": brand.strip(),
                "Quantity": int(quantity),
                "Price": float(price),
                "Reorder Quantity": int(reorder_quantity),
                "Last Updated Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Updated By": current_user,
            }
        ]
    )
    st.session_state.inventory_df = pd.concat([st.session_state.inventory_df, new_row], ignore_index=True)
    write_sheet("Inventory", st.session_state.inventory_df)
    log_action(current_user, "Inventory Added", f"Item ID: {next_item_id}, Item Name: {item_name.strip()}")
    st.rerun()


@st.dialog("Update Or Delete Inventory Item")
def _manage_inventory_dialog(current_user: str) -> None:
    inventory_df = st.session_state.inventory_df.copy()
    if inventory_df.empty:
        st.info("No inventory items available.")
        return

    inventory_df["_label"] = (
        inventory_df["Item ID"].astype(str).str.strip() + " | " + inventory_df["Item Name"].astype(str).str.strip()
    )
    selected_label = st.selectbox("Select Item (Item ID | Item Name)", inventory_df["_label"].tolist())
    selected_row = inventory_df[inventory_df["_label"] == selected_label].iloc[0]
    selected_index = selected_row.name
    original_quantity = int(float(selected_row["Quantity"] or 0))

    st.text_input("Item ID", value=str(selected_row["Item ID"]), disabled=True)
    item_name = st.text_input("Item Name", value=str(selected_row["Item Name"]))
    brand = st.text_input("Brand", value=str(selected_row["Brand"]))

    c1, c2, c3 = st.columns(3)
    with c1:
        quantity = st.number_input("Quantity", min_value=0, step=1, value=original_quantity)
    with c2:
        price = st.number_input("Price", min_value=0.0, step=0.01, value=float(selected_row["Price"] or 0.0), format="%.2f")
    with c3:
        reorder_quantity = st.number_input(
            "Reorder Quantity",
            min_value=0,
            step=1,
            value=int(float(selected_row["Reorder Quantity"] or 0)),
        )

    reason_options = ["Incorrect Item Description", "Restock Inventory","Damaged/Faulty Product", "Duplicate entry", "Others"]
    quantity_changed = quantity != original_quantity

    if quantity_changed:
        st.subheader("Reason for Quantity Change")
        quantity_reason = st.selectbox("Select Reason", reason_options, key="qty_reason")
        quantity_reason_detail = ""
        if quantity_reason == "Others":
            quantity_reason_detail = st.text_input("Please specify reason", key="qty_reason_detail")

    if "confirm_delete" not in st.session_state:
        st.session_state.confirm_delete = False

    b1, b2 = st.columns(2)
    with b1:
        update_clicked = st.button("Update Item", width="stretch")
    with b2:
        if not st.session_state.confirm_delete:
            delete_clicked = st.button("Delete Item", width="stretch")
            if delete_clicked:
                st.session_state.confirm_delete = True

    if st.session_state.confirm_delete:
        st.subheader("Confirm Deletion")
        st.warning("Are you sure you want to delete this item?")
        
        delete_reason = st.selectbox("Select Reason for Deletion", reason_options, key="del_reason")
        delete_reason_detail = ""
        if delete_reason == "Others":
            delete_reason_detail = st.text_input("Please specify reason", key="del_reason_detail")

        c_b1, c_b2 = st.columns(2)
        with c_b1:
            if st.button("Confirm Delete", type="primary", width="stretch"):
                if delete_reason == "Others" and not delete_reason_detail.strip():
                    st.error("Please specify the reason for deletion.")
                else:
                    deleted_item_id = st.session_state.inventory_df.at[selected_index, "Item ID"]
                    st.session_state.inventory_df = st.session_state.inventory_df.drop(index=selected_index).reset_index(drop=True)
                    write_sheet("Inventory", st.session_state.inventory_df)
                    
                    full_reason = delete_reason_detail if delete_reason == "Others" else delete_reason
                    log_action(
                        current_user,
                        "Inventory Deleted",
                        f"Item ID: {deleted_item_id}, Reason: {full_reason}",
                    )
                    st.session_state.confirm_delete = False
                    st.success("Item deleted successfully!")
                    st.rerun()
        
        with c_b2:
            if st.button("Cancel", width="stretch"):
                st.session_state.confirm_delete = False

    if update_clicked:
        if not item_name.strip():
            st.error("Item Name is required.")
            return
        if not brand.strip():
            st.error("Brand is required.")
            return
        
        if quantity_changed and quantity_reason == "Others" and not quantity_reason_detail.strip():
            st.error("Please specify the reason for quantity change.")
            return

        now_text = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        st.session_state.inventory_df.at[selected_index, "Item Name"] = item_name.strip()
        st.session_state.inventory_df.at[selected_index, "Brand"] = brand.strip()
        st.session_state.inventory_df.at[selected_index, "Quantity"] = int(quantity)
        st.session_state.inventory_df.at[selected_index, "Price"] = float(price)
        st.session_state.inventory_df.at[selected_index, "Reorder Quantity"] = int(reorder_quantity)
        st.session_state.inventory_df.at[selected_index, "Last Updated Time"] = now_text
        st.session_state.inventory_df.at[selected_index, "Updated By"] = current_user

        write_sheet("Inventory", st.session_state.inventory_df)
        
        qty_log = ""
        if quantity_changed:
            full_reason = quantity_reason_detail if quantity_reason == "Others" else quantity_reason
            qty_log = f", Qty Change ({original_quantity} → {quantity}): {full_reason}"
        
        log_action(current_user, "Inventory Updated", f"Item ID: {selected_row['Item ID']}{qty_log}")
        st.success("Item updated successfully!")
        st.rerun()


def inventory_page():
    st.title("Inventory")

    required_columns = [
        "Item ID",
        "Item Name",
        "Brand",
        "Quantity",
        "Price",
        "Reorder Quantity",
        "Last Updated Time",
        "Updated By",
    ]

    st.session_state.inventory_df = read_sheet("Inventory", columns=required_columns)

    for col in required_columns:
        if col not in st.session_state.inventory_df.columns:
            st.session_state.inventory_df[col] = ""
    st.session_state.inventory_df = st.session_state.inventory_df[required_columns]

    current_user = st.session_state.get("username", "Unknown")

    c1, c2 = st.columns(2)
    with c1:
        if st.button("Add New Inventory", width="stretch"):
            _add_inventory_dialog(current_user)
    with c2:
        if st.button("Update/Delete Inventory", width="stretch"):
            _manage_inventory_dialog(current_user)

    st.dataframe(
        st.session_state.inventory_df,
        key="inventory_table",
        width="stretch",
        hide_index=True,
        height=520,
        column_config={
            "Quantity": st.column_config.NumberColumn("Quantity", format="%d"),
            "Price": st.column_config.NumberColumn("Price", format="%.2f"),
            "Reorder Quantity": st.column_config.NumberColumn("Reorder Quantity", format="%d"),
        },
    )


