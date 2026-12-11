"""Append any Sheet columns this version needs (e.g. leader_chat_id) to the header row.

    uv run python scripts/add_sheet_columns.py           # dry run: list missing columns
    uv run python scripts/add_sheet_columns.py --apply   # write the header cells

Only header cells to the right of the existing ones are written; data is untouched.
"""

import argparse
import sys

import gspread
from gspread.utils import ValueInputOption, rowcol_to_a1

from hackpilot.arrival.adapters.sheet_schema import SHEET_COLUMNS
from hackpilot.arrival.config import load_settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    settings = load_settings()
    client = gspread.service_account(filename=str(settings.google_creds_path))
    worksheet = client.open_by_key(settings.google_sheet_id).worksheet(
        settings.google_worksheet_name
    )
    header = [h.strip() for h in worksheet.row_values(1)]
    missing = [c for c in SHEET_COLUMNS if c not in header]
    if not missing:
        print("Header already has every column.")
        return 0
    start = len(header) + 1
    cells = f"{rowcol_to_a1(1, start)}:{rowcol_to_a1(1, start + len(missing) - 1)}"
    print(f"Missing columns: {missing} -> header cells {cells}")
    if not args.apply:
        print("Dry run. Re-run with --apply to add them.")
        return 0
    if worksheet.col_count < start + len(missing) - 1:
        worksheet.add_cols(start + len(missing) - 1 - worksheet.col_count)
    worksheet.update(values=[missing], range_name=cells, value_input_option=ValueInputOption.raw)
    print("Added.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
