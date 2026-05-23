from datetime import datetime
from pathlib import Path

import pandas as pd


DATA_FILE = Path.cwd() / "fm_records.xlsx"
LOG_FILE = Path.cwd() / "user_actions_log.xlsx"


def _align_columns(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    aligned = df.copy()
    for col in columns:
        if col not in aligned.columns:
            aligned[col] = ""
    return aligned[columns]


def read_sheet(sheet_name: str, columns: list[str] | None = None) -> pd.DataFrame:
    if not DATA_FILE.exists():
        return pd.DataFrame(columns=columns or [])

    try:
        df = pd.read_excel(DATA_FILE, sheet_name=sheet_name)
    except ValueError:
        return pd.DataFrame(columns=columns or [])

    if columns:
        return _align_columns(df, columns)
    return df


def write_sheet(sheet_name: str, df: pd.DataFrame) -> None:
    if DATA_FILE.exists():
        with pd.ExcelWriter(DATA_FILE, engine="openpyxl", mode="a", if_sheet_exists="replace") as writer:
            df.to_excel(writer, sheet_name=sheet_name, index=False)
    else:
        with pd.ExcelWriter(DATA_FILE, engine="openpyxl", mode="w") as writer:
            df.to_excel(writer, sheet_name=sheet_name, index=False)


def append_to_sheet(sheet_name: str, new_df: pd.DataFrame, columns: list[str] | None = None) -> None:
    existing_df = read_sheet(sheet_name, columns=columns)
    if columns:
        new_df = _align_columns(new_df, columns)
    final_df = pd.concat([existing_df, new_df], ignore_index=True)
    write_sheet(sheet_name, final_df)


def log_action(username: str, action: str, details: str = "") -> None:
    log_row = pd.DataFrame(
        [
            {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Username": username,
                "Action": action,
                "Details": details,
            }
        ]
    )

    if LOG_FILE.exists():
        existing = pd.read_excel(LOG_FILE)
        final_df = pd.concat([existing, log_row], ignore_index=True)
    else:
        final_df = log_row

    final_df.to_excel(LOG_FILE, index=False)
