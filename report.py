"""Excel summary export for people who want the numbers outside the dashboard."""
from __future__ import annotations

import io

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import analytics as a


def build_report(valid: pd.DataFrame, k: dict, clean_result: a.CleanResult, freq: str, source_name: str) -> bytes:
    cust = a.customer_table(valid)
    cs = a.customer_summary(cust)
    summary = pd.DataFrame([
        ("Source file", source_name),
        ("Period", f"{valid['order_date'].min():%d %b %Y} to {valid['order_date'].max():%d %b %Y}" if len(valid) else "-"),
        ("Gross sales (all valid orders)", round(k["gross"], 2)),
        ("Net revenue (excl. cancelled & returned)", round(k["net"], 2)),
        ("Orders placed", int(k["orders"])),
        ("Orders counted in net revenue", int(k["net_orders"])),
        ("Average order value", round(k["aov"], 2)),
        ("Units sold", int(k["units"])),
        ("Unique customers", int(k["customers"])),
        ("Repeat customer rate", round(cs["repeat_rate"], 4)),
        ("Cancelled orders", int(k["cancelled_orders"])),
        ("Cancellation rate", round(k["cancel_rate"], 4)),
        ("Sales lost to cancellations", round(k["cancelled_value"], 2)),
        ("Returned orders", int(k["returned_orders"])),
        ("Rows in file", clean_result.total_rows),
        ("Invalid rows excluded", clean_result.invalid_rows),
    ], columns=["Metric", "Value"])

    prod = a.product_table(valid).rename(columns={
        "product_name": "Product", "category": "Category", "revenue": "Net revenue", "units": "Units",
        "orders": "Orders", "placed": "Orders placed", "cancelled": "Cancelled orders", "cancel_rate": "Cancellation rate"})
    sheets = {
        "Summary": summary,
        "Sales trend": a.sales_trend(valid, freq).rename(columns={"period": "Period", "revenue": "Net revenue", "orders": "Orders"}),
        "Order status": a.status_breakdown(valid).rename(columns={"status": "Status", "orders": "Orders", "value": "Value"}),
        "Products": prod,
        "Categories": a.category_sales(valid).rename(columns={"category": "Category", "revenue": "Net revenue", "units": "Units", "orders": "Orders"}),
        "Top customers": cust.head(50).rename(columns={"customer_id": "Customer ID", "customer": "Customer", "orders": "Orders",
                                                       "spend": "Spend", "last_order": "Last order", "city": "City", "avg_order": "Avg order"}),
        "Cancellation reasons": a.cancellation_reasons(valid).rename(columns={"reason": "Reason", "orders": "Orders", "value": "Value"}),
        "Invalid rows": clean_result.invalid,
    }
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for c in ws[1]:
                c.font = Font(name="Arial", bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="0E7C86")
                c.alignment = Alignment(vertical="center")
            for i, col in enumerate(df.columns, start=1):
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200).tolist()]) + 3
                ws.column_dimensions[get_column_letter(i)].width = min(width, 48)
                for cell in ws[get_column_letter(i)][1:]:
                    cell.font = Font(name="Arial")
                    if isinstance(cell.value, float):
                        cell.number_format = "0.0%" if "rate" in str(col).lower() else "#,##0.00"
            ws.freeze_panes = "A2"
        s = xw.sheets["Summary"]
        for row in s.iter_rows(min_row=2, min_col=2, max_col=2):
            for cell in row:
                cell.alignment = Alignment(horizontal="left")
        for r_i, metric in enumerate(summary["Metric"], start=2):
            if "rate" in metric.lower():
                s.cell(row=r_i, column=2).number_format = "0.0%"
    return buf.getvalue()
