"""Generate realistic dummy sales files (CSV + Excel) for testing and demos.

Run:  python generate_dummy_data.py
Output goes to ./sample_data/ . The data is random but seeded, so every run
produces identical files.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OUT_DIR = Path(__file__).parent / "sample_data"

# (product_id, name, category, base price)
PRODUCTS = [
    ("P001", "Wireless Earbuds Pro", "Electronics", 2499),
    ("P002", "Smart Watch Active", "Electronics", 3999),
    ("P003", "Bluetooth Speaker Mini", "Electronics", 1799),
    ("P004", "Power Bank 20000mAh", "Electronics", 1499),
    ("P005", "4K Action Camera", "Electronics", 8999),
    ("P006", "Mechanical Keyboard", "Electronics", 3299),
    ("P007", "Cotton Crew T-Shirt", "Fashion", 599),
    ("P008", "Slim Fit Jeans", "Fashion", 1799),
    ("P009", "Running Shoes Flex", "Fashion", 2999),
    ("P010", "Leather Wallet", "Fashion", 899),
    ("P011", "Hooded Sweatshirt", "Fashion", 1499),
    ("P012", "Stainless Steel Bottle", "Home & Kitchen", 649),
    ("P013", "Non-stick Cookware Set", "Home & Kitchen", 2799),
    ("P014", "Air Fryer 4L", "Home & Kitchen", 5499),
    ("P015", "Cotton Bedsheet Set", "Home & Kitchen", 1299),
    ("P016", "LED Desk Lamp", "Home & Kitchen", 799),
    ("P017", "Vitamin C Face Serum", "Beauty", 549),
    ("P018", "Herbal Shampoo 500ml", "Beauty", 399),
    ("P019", "Electric Trimmer", "Beauty", 1599),
    ("P020", "Perfume Gift Set", "Beauty", 1899),
    ("P021", "Yoga Mat Premium", "Sports & Fitness", 999),
    ("P022", "Adjustable Dumbbell Set", "Sports & Fitness", 4499),
    ("P023", "Badminton Racket Pair", "Sports & Fitness", 1999),
    ("P024", "Resistance Band Kit", "Sports & Fitness", 699),
    ("P025", "Bestseller Fiction Novel", "Books", 349),
    ("P026", "Data Science Handbook", "Books", 899),
    ("P027", "Kids Story Collection", "Books", 449),
    ("P028", "Productivity Planner", "Books", 299),
]
CITIES = ["Chennai", "Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Kolkata", "Ahmedabad", "Kochi", "Jaipur"]
CITY_W = [0.14, 0.17, 0.17, 0.15, 0.11, 0.08, 0.06, 0.04, 0.04, 0.04]
PAYMENTS = ["UPI", "Credit Card", "Debit Card", "Cash on Delivery", "Net Banking", "Wallet"]
PAY_W = [0.38, 0.2, 0.14, 0.17, 0.06, 0.05]
CANCEL_REASONS = [
    "Changed mind", "Found cheaper elsewhere", "Delayed delivery",
    "Ordered by mistake", "Payment issue", "Out of stock",
]
FIRST = ["Aarav", "Vivaan", "Aditya", "Arjun", "Ishaan", "Rohan", "Karthik", "Siddharth", "Ananya", "Diya", "Priya",
         "Meera", "Kavya", "Nisha", "Sneha", "Pooja", "Rahul", "Vikram", "Harini", "Lakshmi", "Suresh", "Deepa",
         "Manoj", "Divya", "Naveen", "Swathi", "Imran", "Fatima", "Joseph", "Maria"]
LAST = ["Sharma", "Iyer", "Reddy", "Nair", "Patel", "Singh", "Kumar", "Menon", "Das", "Gupta", "Rao", "Pillai",
        "Joshi", "Verma", "Khan", "Thomas", "Krishnan", "Bose", "Shetty", "Mehta"]


def make_customers(n: int, rng: np.random.Generator) -> pd.DataFrame:
    names, seen = [], set()
    while len(names) < n:
        nm = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        if nm not in seen or len(seen) > 400:
            names.append(nm)
            seen.add(nm)
    city = rng.choice(CITIES, size=n, p=CITY_W)
    return pd.DataFrame({"customer_id": [f"C{1000 + i}" for i in range(n)], "customer_name": names, "city": city})


def make_orders(start: str, end: str, n_orders: int, seed: int, n_customers: int = 700,
                cancel_spike: bool = False, order_prefix: str = "ORD") -> pd.DataFrame:
    """Return an order-line table (one row per product in an order)."""
    rng = np.random.default_rng(seed)
    customers = make_customers(n_customers, rng)
    # Few customers buy a lot, most buy rarely.
    cust_w = rng.pareto(1.6, n_customers) + 0.2
    cust_w /= cust_w.sum()

    days = pd.date_range(start, end, freq="D")
    # Weekend lift, gentle growth, and festive spikes (Diwali week, Black Friday, year-end).
    w = np.array([1.0 + 0.25 * (d.dayofweek >= 5) for d in days])
    w *= np.linspace(0.85, 1.25, len(days))
    for d_idx, d in enumerate(days):
        if pd.Timestamp("2026-11-03") <= d <= pd.Timestamp("2026-11-09"):
            w[d_idx] *= 1.9
        if pd.Timestamp("2026-11-26") <= d <= pd.Timestamp("2026-11-30"):
            w[d_idx] *= 2.2
        if pd.Timestamp("2026-12-20") <= d <= pd.Timestamp("2026-12-31"):
            w[d_idx] *= 1.4
    w /= w.sum()
    order_days = rng.choice(len(days), size=n_orders, p=w)

    prod_w = rng.pareto(1.2, len(PRODUCTS)) + 0.5
    prod_w /= prod_w.sum()
    pay = rng.choice(PAYMENTS, size=n_orders, p=PAY_W)

    rows = []
    for i in range(n_orders):
        date = days[order_days[i]] + pd.Timedelta(seconds=int(rng.integers(8 * 3600, 23 * 3600)))
        cust = customers.iloc[rng.choice(n_customers, p=cust_w)]
        n_lines = int(rng.choice([1, 2, 3], p=[0.62, 0.28, 0.10]))
        prods = rng.choice(len(PRODUCTS), size=n_lines, replace=False, p=prod_w)
        discount = float(rng.choice([0, 0, 0, 5, 10, 15, 20], p=[0.3, 0.2, 0.15, 0.12, 0.1, 0.08, 0.05]))
        order_id = f"{order_prefix}-{100000 + i}"

        status = rng.choice(["Delivered", "Shipped", "Pending", "Cancelled", "Returned"],
                            p=[0.74, 0.07, 0.04, 0.10, 0.05])
        # The most recent days cannot already be delivered.
        age_days = (days[-1] - date.normalize()).days
        if age_days < 3 and status == "Delivered":
            status = rng.choice(["Shipped", "Pending"])
        reason = ""
        if status == "Cancelled":
            reason = str(rng.choice(CANCEL_REASONS, p=[0.22, 0.18, 0.20, 0.14, 0.16, 0.10]))
        for p_idx in prods:
            pid, name, cat, base = PRODUCTS[p_idx]
            line_status, line_reason = status, reason
            if cancel_spike and cat == "Electronics" and pd.Timestamp("2026-11-20") <= date <= pd.Timestamp("2026-12-02"):
                if status != "Cancelled" and rng.random() < 0.5:
                    line_status, line_reason = "Cancelled", "Delayed delivery"
            rows.append({
                "order_id": order_id,
                "order_date": date,
                "customer_id": cust.customer_id,
                "customer_name": cust.customer_name,
                "city": cust.city,
                "product_id": pid,
                "product_name": name,
                "category": cat,
                "quantity": int(rng.choice([1, 1, 1, 2, 2, 3])) if base < 2000 else int(rng.choice([1, 1, 1, 2])),
                "unit_price": round(base * float(rng.choice([1.0, 1.0, 1.0, 0.95, 1.05])), 2),
                "discount_pct": discount,
                "order_status": line_status,
                "cancellation_reason": line_reason,
                "payment_method": pay[i],
            })
    df = pd.DataFrame(rows)
    # An order has one status: make every line follow its first line.
    first = df.groupby("order_id")[["order_status", "cancellation_reason"]].transform("first")
    if not cancel_spike:
        df[["order_status", "cancellation_reason"]] = first
    else:
        cancelled_any = df.groupby("order_id")["order_status"].transform(lambda s: (s == "Cancelled").any())
        df["order_status"] = np.where(cancelled_any, "Cancelled", df["order_status"])
        reasons = df.groupby("order_id")["cancellation_reason"].transform(lambda s: next((x for x in s if x), ""))
        df["cancellation_reason"] = np.where(cancelled_any, reasons, "")
        df.loc[~cancelled_any, "order_status"] = first.loc[~cancelled_any, "order_status"]
    return df.sort_values(["order_date", "order_id"]).reset_index(drop=True)


def inject_issues(df: pd.DataFrame, rate: float, seed: int) -> pd.DataFrame:
    """Corrupt a share of rows the way real exports go wrong."""
    rng = np.random.default_rng(seed)
    out = df.copy()
    out["order_date"] = out["order_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
    out["quantity"] = out["quantity"].astype(object)
    out["unit_price"] = out["unit_price"].astype(object)
    n_bad = int(len(out) * rate)
    bad_idx = rng.choice(out.index, size=n_bad, replace=False)
    def setv(col, val):
        def _f(r):
            out.at[r, col] = val() if callable(val) else val
        return _f

    fixers = [
        setv("customer_id", None),                       # missing customer
        setv("order_id", None),                          # missing order id
        setv("quantity", lambda: -int(rng.integers(1, 4))),  # negative quantity
        setv("quantity", "two"),                         # non-numeric quantity
        setv("unit_price", 0),                           # zero price
        setv("unit_price", None),                        # missing price
        setv("order_date", "not available"),             # unreadable date
        setv("order_date", "2027-03-15 10:00:00"),       # date in the future
        setv("order_status", "???"),                     # unknown status
        setv("discount_pct", 150),                       # impossible discount
        setv("product_name", None),                      # missing product
    ]
    weights = np.array([2, 1, 2, 1, 2, 2, 1, 1, 1, 1, 1], dtype=float)
    weights /= weights.sum()
    for r in bad_idx:
        fixers[int(rng.choice(len(fixers), p=weights))](r)
    # Exact duplicate rows (double-posted lines).
    dupes = out.sample(n=max(3, int(len(out) * rate * 0.35)), random_state=seed)
    out = pd.concat([out, dupes], ignore_index=True).sample(frac=1, random_state=seed).reset_index(drop=True)
    # Messy casing / spacing in statuses, as typed by humans.
    mask = out["order_status"].isin(["Delivered", "Shipped"]) & (rng.random(len(out)) < 0.04)
    out.loc[mask, "order_status"] = out.loc[mask, "order_status"].str.upper()
    return out


def to_alt_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Same data, different column names, as another team's export might use."""
    out = df.copy()
    parsed = pd.to_datetime(out["order_date"], errors="coerce")
    out["order_date"] = parsed.dt.strftime("%d-%b-%Y").where(parsed.notna(), out["order_date"])
    out = out.rename(columns={
        "order_id": "Order No", "order_date": "Date", "customer_id": "Customer Email",
        "customer_name": "Customer", "product_id": "SKU", "product_name": "Item",
        "category": "Product Category", "quantity": "Qty", "unit_price": "Price",
        "discount_pct": "Discount %", "order_status": "Status",
        "cancellation_reason": "Cancel Reason", "payment_method": "Payment Mode", "city": "Ship To City",
    })
    out["Customer Email"] = out["Customer Email"].str.lower().str.replace("c", "user", regex=False) + "@mail.example"
    return out


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)

    q3 = make_orders("2026-07-01", "2026-09-30", 1800, seed=11)
    q3.assign(order_date=q3["order_date"].dt.strftime("%Y-%m-%d %H:%M:%S")).to_csv(
        OUT_DIR / "01_sales_jul_sep_2026_clean.csv", index=False)

    q4 = make_orders("2026-10-01", "2026-12-13", 2400, seed=22)
    inject_issues(q4, rate=0.06, seed=22).to_csv(OUT_DIR / "02_sales_oct_dec_2026_messy.csv", index=False)

    h2 = make_orders("2026-07-01", "2026-12-13", 4200, seed=33)
    h2_x = inject_issues(h2, rate=0.02, seed=33)
    notes = pd.DataFrame({"Note": [
        "Half-year order export (Jul-Dec 2026).",
        "Data sits on the 'Orders' sheet; this sheet is ignored by the dashboard.",
        "Approx. 2% of rows carry deliberate data-quality problems for demo purposes.",
    ]})
    with pd.ExcelWriter(OUT_DIR / "03_sales_h2_2026_full.xlsx") as xw:
        notes.to_excel(xw, sheet_name="Notes", index=False)
        h2_x.to_excel(xw, sheet_name="Orders", index=False)

    dec = make_orders("2026-12-01", "2026-12-13", 700, seed=44, n_customers=350, order_prefix="DEC")
    dec_alt = to_alt_columns(inject_issues(dec, rate=0.03, seed=44))
    dec_alt.to_excel(OUT_DIR / "04_sales_december_2026_alt_columns.xlsx", index=False)

    nov = make_orders("2026-11-01", "2026-11-30", 1500, seed=55, cancel_spike=True, order_prefix="NOV")
    nov.assign(order_date=nov["order_date"].dt.strftime("%Y-%m-%d %H:%M:%S")).to_csv(
        OUT_DIR / "05_sales_nov_2026_cancellation_spike.csv", index=False)

    demo = make_orders("2026-11-15", "2026-12-13", 300, seed=66, n_customers=120, order_prefix="DEMO")
    inject_issues(demo, rate=0.05, seed=66).to_csv(OUT_DIR / "06_sales_quick_demo_small.csv", index=False)

    for f in sorted(OUT_DIR.iterdir()):
        print(f"{f.name:<48} {f.stat().st_size / 1024:8.1f} KB")


if __name__ == "__main__":
    main()
