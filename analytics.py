"""Data loading, validation and metric calculations for the sales dashboard.

Nothing in here depends on Streamlit, so it can be unit-tested or reused in a notebook.

Definitions used everywhere
---------------------------
* A *row* is one product line inside an order. An *order* is a unique order_id.
* Rows with any data problem are set aside as "invalid" and excluded from every number.
* Gross sales     = value of all valid orders placed (any status).
* Net revenue     = gross sales minus Cancelled and Returned orders.
* Cancelled / Returned value is reported separately so nothing disappears silently.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import BinaryIO

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Column mapping
# --------------------------------------------------------------------------- #
REQUIRED = ["order_id", "order_date", "product_name", "quantity", "unit_price", "order_status"]
OPTIONAL = ["customer_id", "customer_name", "product_id", "category", "discount_pct",
            "cancellation_reason", "payment_method", "city"]

ALIASES: dict[str, list[str]] = {
    "order_id": ["order_id", "order_no", "order_number", "orderid", "order", "invoice_no", "invoice_number"],
    "order_date": ["order_date", "date", "order_datetime", "purchase_date", "created_at", "ordered_on", "timestamp"],
    "customer_id": ["customer_id", "customer_email", "customerid", "cust_id", "user_id", "buyer_id", "email"],
    "customer_name": ["customer_name", "customer", "buyer", "buyer_name", "name"],
    "product_id": ["product_id", "sku", "item_id", "productid", "sku_id"],
    "product_name": ["product_name", "product", "item", "item_name", "title", "product_title"],
    "category": ["category", "product_category", "department", "item_category"],
    "quantity": ["quantity", "qty", "units", "units_sold", "quantity_ordered"],
    "unit_price": ["unit_price", "price", "item_price", "selling_price", "rate", "price_per_unit"],
    "discount_pct": ["discount_pct", "discount", "discount_percent", "discount_percentage", "disc"],
    "order_status": ["order_status", "status", "state", "fulfilment_status", "fulfillment_status"],
    "cancellation_reason": ["cancellation_reason", "cancel_reason", "reason", "cancelled_reason"],
    "payment_method": ["payment_method", "payment_mode", "payment", "payment_type"],
    "city": ["city", "ship_to_city", "shipping_city", "customer_city", "location"],
}

STATUS_MAP = {
    "delivered": "Delivered", "completed": "Delivered", "complete": "Delivered", "fulfilled": "Delivered",
    "shipped": "Shipped", "dispatched": "Shipped", "in transit": "Shipped", "out for delivery": "Shipped",
    "pending": "Pending", "processing": "Pending", "placed": "Pending", "confirmed": "Pending",
    "cancelled": "Cancelled", "canceled": "Cancelled", "cancel": "Cancelled",
    "returned": "Returned", "return": "Returned", "refunded": "Returned",
}
STATUS_ORDER = ["Delivered", "Shipped", "Pending", "Cancelled", "Returned"]


class DataFormatError(ValueError):
    """Raised when the uploaded file cannot be used; the message is safe to show to users."""


def _norm(name: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def load_table(source: str | BinaryIO | io.BytesIO, filename: str | None = None) -> pd.DataFrame:
    """Read a CSV or Excel file. For Excel, the sheet with the most rows is used."""
    name = (filename or (source if isinstance(source, str) else getattr(source, "name", ""))).lower()
    try:
        if name.endswith(".csv"):
            return pd.read_csv(source, dtype=str, keep_default_na=True, skipinitialspace=True)
        if name.endswith((".xlsx", ".xlsm", ".xls")):
            sheets = pd.read_excel(source, sheet_name=None, dtype=str)
            if not sheets:
                raise DataFormatError("The Excel file has no sheets.")
            return max(sheets.values(), key=len)
    except DataFormatError:
        raise
    except Exception as exc:  # corrupt file, wrong format, etc.
        raise DataFormatError(f"Could not read this file: {exc}") from exc
    raise DataFormatError("Unsupported file type. Please upload a .csv or .xlsx file.")


def map_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """Rename recognised columns to the standard names. Returns (df, {standard: original})."""
    by_norm = {_norm(c): c for c in df.columns}
    mapping: dict[str, str] = {}
    for std, options in ALIASES.items():
        for opt in options:
            if opt in by_norm and by_norm[opt] not in mapping.values():
                mapping[std] = by_norm[opt]
                break
    missing = [c for c in REQUIRED if c not in mapping]
    if missing:
        raise DataFormatError(
            "These required columns were not found: " + ", ".join(missing)
            + ". Columns in your file: " + ", ".join(map(str, df.columns))
        )
    renamed = df[list(mapping.values())].rename(columns={v: k for k, v in mapping.items()})
    return renamed, mapping


# --------------------------------------------------------------------------- #
# Cleaning & validation
# --------------------------------------------------------------------------- #
@dataclass
class CleanResult:
    valid: pd.DataFrame
    invalid: pd.DataFrame            # original values + 'source_row' + 'issues'
    issue_counts: pd.DataFrame       # columns: issue, rows
    total_rows: int
    mapping: dict[str, str]
    has: dict[str, bool] = field(default_factory=dict)  # which optional columns exist

    @property
    def invalid_rows(self) -> int:
        return len(self.invalid)

    @property
    def invalid_pct(self) -> float:
        return self.invalid_rows / self.total_rows if self.total_rows else 0.0


def clean(raw: pd.DataFrame, today: pd.Timestamp | None = None) -> CleanResult:
    today = (today or pd.Timestamp.today()).normalize()
    df, mapping = map_columns(raw)
    total = len(df)
    df = df.copy()
    df.insert(0, "source_row", np.arange(2, total + 2))  # matches the row number seen in Excel/CSV

    for col in df.columns:
        if col != "source_row":
            df[col] = df[col].astype("object").map(lambda v: v.strip() if isinstance(v, str) else v)
            df[col] = df[col].replace({"": np.nan})

    original = df.copy()

    dates = pd.to_datetime(df["order_date"], errors="coerce", format="mixed")
    qty = pd.to_numeric(df["quantity"], errors="coerce")
    price = pd.to_numeric(df["unit_price"], errors="coerce")
    disc = pd.to_numeric(df["discount_pct"], errors="coerce") if "discount_pct" in df else pd.Series(0.0, index=df.index)
    if "discount_pct" in df:
        disc = disc.where(df["discount_pct"].notna(), 0.0)
    status = df["order_status"].map(lambda v: STATUS_MAP.get(str(v).strip().lower()) if pd.notna(v) else np.nan)

    checks = {
        "Missing order ID": df["order_id"].isna(),
        "Missing or unreadable date": dates.isna(),
        "Date is in the future": dates.notna() & (dates.dt.normalize() > today),
        "Missing product name": df["product_name"].isna(),
        "Quantity missing or not a number": qty.isna(),
        "Quantity is zero or negative": qty.notna() & (qty <= 0),
        "Price missing or not a number": price.isna(),
        "Price is zero or negative": price.notna() & (price <= 0),
        "Discount outside 0–100%": disc.isna() | (disc < 0) | (disc > 100),
        "Unrecognised order status": status.isna(),
    }
    if "customer_id" in df:
        checks["Missing customer"] = df["customer_id"].isna()

    issues = pd.Series([[] for _ in range(total)], index=df.index, dtype=object)
    for label, mask in checks.items():
        for i in df.index[mask.fillna(False).to_numpy()]:
            issues.at[i] = issues.at[i] + [label]

    # Exact duplicates among otherwise-clean rows: keep the first, flag the rest.
    keys = [c for c in ["order_id", "product_id", "product_name", "quantity", "unit_price", "order_date"] if c in df]
    clean_mask = issues.map(len) == 0
    dup = df.loc[clean_mask].duplicated(subset=keys, keep="first")
    for i in dup.index[dup]:
        issues.at[i] = ["Duplicate row"]

    bad = issues.map(len) > 0
    invalid = original.loc[bad].copy()
    invalid["issues"] = issues.loc[bad].map("; ".join)

    valid = pd.DataFrame({
        "source_row": df["source_row"],
        "order_id": df["order_id"].astype(str),
        "order_date": dates,
        "customer_id": df["customer_id"].astype(str) if "customer_id" in df else df["order_id"].astype(str),
        "customer_name": df["customer_name"] if "customer_name" in df else (df["customer_id"] if "customer_id" in df else "Unknown"),
        "product_name": df["product_name"],
        "category": df["category"].fillna("Uncategorised") if "category" in df else "All products",
        "quantity": qty,
        "unit_price": price,
        "discount_pct": disc,
        "order_status": status,
        "cancellation_reason": (df["cancellation_reason"] if "cancellation_reason" in df else pd.Series(np.nan, index=df.index)),
        "payment_method": (df["payment_method"] if "payment_method" in df else pd.Series("Not provided", index=df.index)),
        "city": (df["city"] if "city" in df else pd.Series("Not provided", index=df.index)),
    }).loc[~bad].copy()
    valid["order_date"] = valid["order_date"].dt.normalize()
    valid["line_total"] = valid["quantity"] * valid["unit_price"] * (1 - valid["discount_pct"] / 100)
    # An order has a single status: every line follows the order's first line.
    valid["order_status"] = valid.groupby("order_id")["order_status"].transform("first")
    valid["cancellation_reason"] = valid.groupby("order_id")["cancellation_reason"].transform("first")
    valid["cancellation_reason"] = valid["cancellation_reason"].fillna("Not given")
    valid["customer_name"] = valid["customer_name"].fillna(valid["customer_id"])
    valid = valid.reset_index(drop=True)

    counts = (pd.Series([x for lst in issues for x in lst]).value_counts()
              .rename_axis("issue").reset_index(name="rows")) if bad.any() else pd.DataFrame(columns=["issue", "rows"])

    return CleanResult(
        valid=valid, invalid=invalid.reset_index(drop=True), issue_counts=counts,
        total_rows=total, mapping=mapping,
        has={k: k in mapping for k in OPTIONAL},
    )


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #
def net_lines(valid: pd.DataFrame) -> pd.DataFrame:
    return valid[~valid["order_status"].isin(["Cancelled", "Returned"])]


def orders_table(valid: pd.DataFrame) -> pd.DataFrame:
    """One row per order."""
    g = valid.groupby("order_id", sort=False)
    out = g.agg(order_date=("order_date", "first"), customer_id=("customer_id", "first"),
                customer_name=("customer_name", "first"), status=("order_status", "first"),
                value=("line_total", "sum"), units=("quantity", "sum"),
                reason=("cancellation_reason", "first"), city=("city", "first")).reset_index()
    return out


def kpis(valid: pd.DataFrame) -> dict[str, float]:
    if valid.empty:
        return dict(gross=0, net=0, orders=0, net_orders=0, aov=0, units=0, customers=0, cancelled_orders=0,
                    cancel_rate=0, cancelled_value=0, returned_orders=0, returned_value=0, return_rate=0)
    o = orders_table(valid)
    net = o[~o["status"].isin(["Cancelled", "Returned"])]
    canc, ret = o[o["status"] == "Cancelled"], o[o["status"] == "Returned"]
    n = len(o)
    return dict(
        gross=o["value"].sum(), net=net["value"].sum(), orders=n, net_orders=len(net),
        aov=(net["value"].sum() / len(net)) if len(net) else 0, units=net["units"].sum(),
        customers=net["customer_id"].nunique(),
        cancelled_orders=len(canc), cancel_rate=len(canc) / n, cancelled_value=canc["value"].sum(),
        returned_orders=len(ret), returned_value=ret["value"].sum(), return_rate=len(ret) / n,
    )


def previous_period(valid_all: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame | None:
    """Rows from the window of equal length right before [start, end], or None if there is no such data."""
    span = (end - start).days + 1
    p_end, p_start = start - pd.Timedelta(days=1), start - pd.Timedelta(days=span)
    prev = valid_all[(valid_all["order_date"] >= p_start) & (valid_all["order_date"] <= p_end)]
    # Only compare if the earlier window is at least ~80% covered by data.
    if prev.empty or valid_all["order_date"].min() > p_start + pd.Timedelta(days=int(span * 0.2)):
        return None
    return prev


def pct_change(new: float, old: float) -> float | None:
    return None if not old else (new - old) / abs(old)


def pick_freq(start: pd.Timestamp, end: pd.Timestamp) -> str:
    days = (end - start).days + 1
    return "D" if days <= 45 else ("W" if days <= 200 else "M")


FREQ_LABEL = {"D": "Daily", "W": "Weekly", "M": "Monthly"}


def sales_trend(valid: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Net revenue and order count per period (cancelled / returned excluded)."""
    o = orders_table(valid)
    o = o[~o["status"].isin(["Cancelled", "Returned"])]
    if o.empty:
        return pd.DataFrame(columns=["period", "revenue", "orders"])
    rule = {"D": "D", "W": "W-SUN", "M": "MS"}[freq]
    t = o.set_index("order_date").resample(rule).agg(revenue=("value", "sum"), orders=("order_id", "count"))
    t = t.reset_index().rename(columns={"order_date": "period"})
    if freq == "W":  # label weeks by their first day (Monday)
        t["period"] = t["period"] - pd.Timedelta(days=6)
    return t


def status_breakdown(valid: pd.DataFrame) -> pd.DataFrame:
    o = orders_table(valid)
    s = o.groupby("status").agg(orders=("order_id", "count"), value=("value", "sum")).reset_index()
    s["status"] = pd.Categorical(s["status"], STATUS_ORDER, ordered=True)
    return s.sort_values("status").reset_index(drop=True)


def category_sales(valid: pd.DataFrame) -> pd.DataFrame:
    n = net_lines(valid)
    return (n.groupby("category").agg(revenue=("line_total", "sum"), units=("quantity", "sum"),
                                      orders=("order_id", "nunique"))
            .reset_index().sort_values("revenue", ascending=False).reset_index(drop=True))


def product_table(valid: pd.DataFrame) -> pd.DataFrame:
    """Per-product revenue, units, orders and cancellation rate."""
    n = net_lines(valid)
    sold = n.groupby("product_name").agg(category=("category", "first"), revenue=("line_total", "sum"),
                                         units=("quantity", "sum"), orders=("order_id", "nunique"))
    allp = valid.groupby("product_name").agg(placed=("order_id", "nunique"))
    canc = valid[valid["order_status"] == "Cancelled"].groupby("product_name")["order_id"].nunique().rename("cancelled")
    t = sold.join(allp, how="outer").join(canc).fillna({"revenue": 0, "units": 0, "orders": 0, "cancelled": 0})
    t["category"] = t["category"].fillna(valid.groupby("product_name")["category"].first())
    t["cancel_rate"] = np.where(t["placed"] > 0, t["cancelled"] / t["placed"], 0)
    return t.reset_index().sort_values("revenue", ascending=False).reset_index(drop=True)


def best_selling(valid: pd.DataFrame) -> pd.Series | None:
    """The product with the most units sold (ties broken by revenue); cancelled/returned excluded."""
    p = product_table(valid)
    p = p[p["units"] > 0]
    if p.empty:
        return None
    return p.sort_values(["units", "revenue"], ascending=False).iloc[0]


def customer_table(valid: pd.DataFrame) -> pd.DataFrame:
    o = orders_table(valid)
    o = o[~o["status"].isin(["Cancelled", "Returned"])]
    t = o.groupby("customer_id").agg(customer=("customer_name", "first"), orders=("order_id", "count"),
                                     spend=("value", "sum"), last_order=("order_date", "max"),
                                     city=("city", "first")).reset_index()
    t["avg_order"] = t["spend"] / t["orders"]
    return t.sort_values("spend", ascending=False).reset_index(drop=True)


def customer_summary(cust: pd.DataFrame) -> dict[str, float]:
    if cust.empty:
        return dict(customers=0, repeat_rate=0, avg_orders=0, avg_spend=0, top10_share=0)
    top_n = max(1, int(np.ceil(len(cust) * 0.10)))
    total = cust["spend"].sum()
    return dict(customers=len(cust), repeat_rate=(cust["orders"] >= 2).mean(), avg_orders=cust["orders"].mean(),
                avg_spend=cust["spend"].mean(), top10_share=cust["spend"].head(top_n).sum() / total if total else 0)


def purchase_frequency(cust: pd.DataFrame) -> pd.DataFrame:
    bins = cust["orders"].clip(upper=4).map({1: "1 order", 2: "2 orders", 3: "3 orders", 4: "4+ orders"})
    order = ["1 order", "2 orders", "3 orders", "4+ orders"]
    c = bins.value_counts().reindex(order, fill_value=0)
    return pd.DataFrame({"bucket": order, "customers": c.values})


def city_sales(valid: pd.DataFrame) -> pd.DataFrame:
    n = net_lines(valid)
    return (n.groupby("city").agg(revenue=("line_total", "sum"), orders=("order_id", "nunique"))
            .reset_index().sort_values("revenue", ascending=False).reset_index(drop=True))


def cancellation_reasons(valid: pd.DataFrame) -> pd.DataFrame:
    o = orders_table(valid)
    c = o[o["status"] == "Cancelled"]
    return (c.groupby("reason").agg(orders=("order_id", "count"), value=("value", "sum"))
            .reset_index().sort_values("orders", ascending=False).reset_index(drop=True))


def cancellation_by_category(valid: pd.DataFrame) -> pd.DataFrame:
    placed = valid.groupby("category")["order_id"].nunique().rename("placed")
    canc = valid[valid["order_status"] == "Cancelled"].groupby("category")["order_id"].nunique().rename("cancelled")
    t = pd.concat([placed, canc], axis=1).fillna(0).reset_index()
    t["rate"] = t["cancelled"] / t["placed"]
    return t.sort_values("rate", ascending=False).reset_index(drop=True)


def cancellation_trend(valid: pd.DataFrame, freq: str) -> pd.DataFrame:
    o = orders_table(valid)
    rule = {"D": "D", "W": "W-SUN", "M": "MS"}[freq]
    g = o.set_index("order_date").resample(rule)
    t = pd.DataFrame({"placed": g["order_id"].count(), "cancelled": g["status"].apply(lambda s: (s == "Cancelled").sum())})
    t["rate"] = np.where(t["placed"] > 0, t["cancelled"] / t["placed"], np.nan)
    t = t.reset_index().rename(columns={"order_date": "period"})
    if freq == "W":
        t["period"] = t["period"] - pd.Timedelta(days=6)
    return t


# --------------------------------------------------------------------------- #
# Number formatting
# --------------------------------------------------------------------------- #
def choose_unit(max_value: float, style: str) -> tuple[float, str]:
    """Pick a divisor + suffix so chart axes stay short. style: 'international' or 'indian'."""
    v = abs(max_value)
    if style == "indian":
        for div, suf in ((1e7, " Cr"), (1e5, " L"), (1e3, "K")):
            if v >= div:
                return div, suf
    else:
        for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
            if v >= div:
                return div, suf
    return 1.0, ""


def money(value: float, symbol: str = "₹", style: str = "international") -> str:
    div, suf = choose_unit(value, style)
    if div == 1:
        return f"{symbol}{value:,.0f}"
    return f"{symbol}{value / div:,.2f}{suf}"


def pct(value: float, digits: int = 1) -> str:
    return f"{value * 100:.{digits}f}%"


# --------------------------------------------------------------------------- #
# Plain-English highlights
# --------------------------------------------------------------------------- #
def build_highlights(valid: pd.DataFrame, k: dict[str, float], prev_k: dict[str, float] | None,
                     clean_result: CleanResult, symbol: str, style: str) -> list[tuple[str, str]]:
    """Return [(tone, sentence)] where tone is 'good', 'warn' or 'info'."""
    out: list[tuple[str, str]] = []
    m = lambda x: money(x, symbol, style)
    if valid.empty:
        return [("warn", "No valid orders in the selected range.")]

    if prev_k and prev_k["net"]:
        ch = pct_change(k["net"], prev_k["net"])
        word = "up" if ch >= 0 else "down"
        out.append(("good" if ch >= 0 else "warn",
                    f"Net revenue was {m(k['net'])}, {word} {abs(ch) * 100:.1f}% from the previous period."))
    else:
        out.append(("info", f"Net revenue was {m(k['net'])} from {k['net_orders']:,.0f} completed or in-progress orders."))

    prod = product_table(valid)
    cat = category_sales(valid)
    if not prod.empty and prod.iloc[0]["revenue"] > 0:
        out.append(("info", f"Top product: {prod.iloc[0]['product_name']} ({m(prod.iloc[0]['revenue'])}). "
                            f"Top category: {cat.iloc[0]['category']}, {cat.iloc[0]['revenue'] / max(k['net'], 1) * 100:.0f}% of net revenue."))

    t = sales_trend(valid, "D")
    if not t.empty:
        peak = t.loc[t["revenue"].idxmax()]
        out.append(("info", f"Best day: {peak['period']:%d %b %Y} with {m(peak['revenue'])} across {int(peak['orders'])} orders."))

    if k["cancel_rate"] >= 0.12:
        tone = "warn"
    else:
        tone = "info"
    reasons = cancellation_reasons(valid)
    top_reason = f" Most common reason: {reasons.iloc[0]['reason']}." if len(reasons) and reasons.iloc[0]["reason"] != "Not given" else ""
    out.append((tone, f"{pct(k['cancel_rate'])} of orders were cancelled ({k['cancelled_orders']:,.0f} orders, "
                      f"{m(k['cancelled_value'])} in lost sales).{top_reason}"))
    cc = cancellation_by_category(valid)
    cc = cc[cc["placed"] >= 30]
    if len(cc) and cc.iloc[0]["rate"] > max(k["cancel_rate"] * 1.4, 0.08):
        out.append(("warn", f"{cc.iloc[0]['category']} has the highest cancellation rate at {pct(cc.iloc[0]['rate'])}, "
                            f"well above the {pct(k['cancel_rate'])} average."))

    cs = customer_summary(customer_table(valid))
    out.append(("info", f"{pct(cs['repeat_rate'], 0)} of customers bought more than once. The top 10% of customers "
                        f"generated {pct(cs['top10_share'], 0)} of revenue."))

    if clean_result.invalid_rows:
        tone = "warn" if clean_result.invalid_pct > 0.03 else "info"
        top_issue = clean_result.issue_counts.iloc[0]["issue"].lower()
        out.append((tone, f"{clean_result.invalid_rows:,} of {clean_result.total_rows:,} rows ({pct(clean_result.invalid_pct)}) "
                          f"were set aside as invalid and excluded. Most common problem: {top_issue}."))
    else:
        out.append(("good", "All rows passed the data-quality checks."))
    return out
