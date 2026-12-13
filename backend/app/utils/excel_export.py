from decimal import Decimal
import io
from typing import Any

from openpyxl import Workbook


def generate_financial_report_xlsx(
    *,
    revenue_rows: list[dict[str, Any]],
    expense_rows: list[dict[str, Any]],
    profitability_rows: list[dict[str, Any]],
) -> bytes:
    """Create a multi-sheet Excel financial report workbook and return raw bytes."""
    wb = Workbook()

    ws_rev = wb.active
    assert ws_rev is not None
    ws_rev.title = "Revenue"
    ws_rev.append(["Month", "Billed (INR)", "Collected (INR)", "Outstanding (INR)"])
    for row in revenue_rows:
        ws_rev.append([
            row["month"],
            float(Decimal(str(row["billed"]))),
            float(Decimal(str(row["collected"]))),
            float(Decimal(str(row["outstanding"]))),
        ])

    ws_exp = wb.create_sheet("Expenses")
    ws_exp.append(["Month", "Category", "Total (INR)"])
    for row in expense_rows:
        ws_exp.append([
            row["month"],
            row["category"],
            float(Decimal(str(row["total"]))),
        ])

    ws_prof = wb.create_sheet("Property Profitability")
    ws_prof.append(["Property", "Collected Revenue (INR)", "Expenses (INR)", "Net Operating Income (INR)"])
    for row in profitability_rows:
        ws_prof.append([
            row["property_name"],
            float(Decimal(str(row["collected_revenue"]))),
            float(Decimal(str(row["total_expenses"]))),
            float(Decimal(str(row["net_operating_income"]))),
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
