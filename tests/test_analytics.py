import io
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analytics as a  # noqa: E402

TODAY = pd.Timestamp("2026-12-14")


def make(rows):
    cols = ["order_id", "order_date", "customer_id", "product_name", "category", "quantity", "unit_price", "order_status"]
    return pd.DataFrame(rows, columns=cols).astype(object)


BASE = [
    ["O1", "2026-12-01", "C1", "Mug", "Home", 2, 100, "Delivered"],
    ["O2", "2026-12-02", "C1", "Mug", "Home", 1, 100, "Cancelled"],
    ["O3", "2026-12-03", "C2", "Lamp", "Home", 1, 500, "Returned"],
    ["O4", "2026-12-04", "C3", "Lamp", "Home", 1, 500, "shipped"],
]


def test_revenue_definitions():
    r = a.clean(make(BASE), today=TODAY)
    k = a.kpis(r.valid)
    assert r.invalid_rows == 0
    assert k["orders"] == 4 and k["net_orders"] == 2
    assert k["gross"] == 200 + 100 + 500 + 500
    assert k["net"] == 200 + 500            # cancelled and returned excluded
    assert k["cancel_rate"] == 0.25 and k["cancelled_value"] == 100
    assert k["customers"] == 2              # C1 and C3 have a counted order


def test_discount_applied():
    rows = [["O1", "2026-12-01", "C1", "Mug", "Home", 2, 100, "Delivered"]]
    df = make(rows)
    df["discount_pct"] = "10"
    v = a.clean(df, today=TODAY).valid
    assert v["line_total"].iloc[0] == pytest.approx(180)


@pytest.mark.parametrize("row,issue", [
    ([None, "2026-12-01", "C1", "Mug", "Home", 1, 100, "Delivered"], "Missing order ID"),
    (["O9", "garbage", "C1", "Mug", "Home", 1, 100, "Delivered"], "Missing or unreadable date"),
    (["O9", "2027-01-01", "C1", "Mug", "Home", 1, 100, "Delivered"], "Date is in the future"),
    (["O9", "2026-12-01", None, "Mug", "Home", 1, 100, "Delivered"], "Missing customer"),
    (["O9", "2026-12-01", "C1", None, "Home", 1, 100, "Delivered"], "Missing product name"),
    (["O9", "2026-12-01", "C1", "Mug", "Home", "two", 100, "Delivered"], "Quantity missing or not a number"),
    (["O9", "2026-12-01", "C1", "Mug", "Home", -1, 100, "Delivered"], "Quantity is zero or negative"),
    (["O9", "2026-12-01", "C1", "Mug", "Home", 1, 0, "Delivered"], "Price is zero or negative"),
    (["O9", "2026-12-01", "C1", "Mug", "Home", 1, None, "Delivered"], "Price missing or not a number"),
    (["O9", "2026-12-01", "C1", "Mug", "Home", 1, 100, "???"], "Unrecognised order status"),
])
def test_each_invalid_rule(row, issue):
    r = a.clean(make(BASE + [row]), today=TODAY)
    assert r.invalid_rows == 1
    assert issue in r.invalid["issues"].iloc[0]
    assert len(r.valid) == len(BASE)          # the good rows are untouched


def test_duplicates_flagged_once():
    r = a.clean(make(BASE + [BASE[0]]), today=TODAY)
    assert r.invalid_rows == 1 and r.invalid["issues"].iloc[0] == "Duplicate row"
    assert r.invalid["source_row"].iloc[0] == len(BASE) + 2


def test_status_synonyms_and_case():
    rows = [["O1", "2026-12-01", "C1", "Mug", "Home", 1, 10, s] for s in ["COMPLETED", "canceled", " Dispatched "]]
    rows = [[f"O{i}"] + r[1:] for i, r in enumerate(rows)]
    v = a.clean(make(rows), today=TODAY).valid
    assert sorted(v["order_status"]) == ["Cancelled", "Delivered", "Shipped"]


def test_alias_columns_and_missing_required():
    df = pd.DataFrame({"Order No": ["1"], "Date": ["01-Dec-2026"], "Customer Email": ["a@x.com"], "Item": ["Mug"],
                       "Qty": ["1"], "Price": ["10"], "Status": ["Delivered"]})
    r = a.clean(df, today=TODAY)
    assert r.invalid_rows == 0 and r.has["customer_id"]
    with pytest.raises(a.DataFormatError, match="required columns"):
        a.clean(pd.DataFrame({"foo": [1]}), today=TODAY)


def test_excel_uses_largest_sheet(tmp_path):
    p = tmp_path / "x.xlsx"
    with pd.ExcelWriter(p) as xw:
        pd.DataFrame({"note": ["hi"]}).to_excel(xw, sheet_name="Notes", index=False)
        make(BASE).to_excel(xw, sheet_name="Orders", index=False)
    assert len(a.load_table(str(p))) == len(BASE)


def test_unsupported_file():
    with pytest.raises(a.DataFormatError):
        a.load_table(io.BytesIO(b"x"), "data.txt")


def test_previous_period_and_money():
    r = a.clean(make(BASE), today=TODAY)
    assert a.previous_period(r.valid, pd.Timestamp("2026-12-03"), pd.Timestamp("2026-12-04")) is not None
    assert a.previous_period(r.valid, pd.Timestamp("2026-12-01"), pd.Timestamp("2026-12-04")) is None
    assert a.money(1_234_567, "₹", "indian") == "₹12.35 L"
    assert a.money(1_234_567, "$", "international") == "$1.23M"
    assert a.money(950, "$") == "$950"


def test_best_selling_uses_units_and_excludes_cancelled():
    rows = [
        ["O1", "2026-12-01", "C1", "Mug", "Home", 5, 10, "Cancelled"],   # cancelled units must not count
        ["O2", "2026-12-01", "C1", "Lamp", "Home", 2, 500, "Delivered"],
        ["O3", "2026-12-02", "C2", "Mug", "Home", 1, 10, "Delivered"],
        ["O4", "2026-12-02", "C3", "Mug", "Home", 2, 10, "Delivered"],
    ]
    top = a.best_selling(a.clean(make(rows), today=TODAY).valid)
    assert top["product_name"] == "Mug" and top["units"] == 3
    assert a.best_selling(a.clean(make(rows[:1]), today=TODAY).valid) is None
