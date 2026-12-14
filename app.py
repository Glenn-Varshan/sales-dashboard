"""Sales dashboard for leadership.  Run with:  streamlit run app.py"""
from __future__ import annotations

import html
import io
from pathlib import Path

import pandas as pd
import streamlit as st

import analytics
import charts
from report import build_report

st.set_page_config(page_title="Sales dashboard", page_icon="📊", layout="wide")

SAMPLE_DIR = Path(__file__).parent / "sample_data"
SAMPLE_AS_OF = pd.Timestamp("2026-12-14")  # "today" for the future-date check on the bundled sample files
PLOT_CFG = {"displayModeBar": False}

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, .stApp, [data-testid="stSidebar"] { font-family: Inter, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }
.block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1360px; }
#MainMenu, footer { visibility: hidden; }
h1.page-title { font-size: 2.1rem; font-weight: 700; letter-spacing: -0.02em; color: #16202E; margin: 0; padding: 0; }
.page-sub { color: #5B6B7F; font-size: 1.02rem; margin: .3rem 0 1.4rem; }
.kpi { background: #fff; border: 1px solid #E6EBF1; border-left: 5px solid #0E7C86; border-radius: 12px;
       padding: 16px 20px 14px; height: 100%; }
.kpi.alert { border-left-color: #D9483B; } .kpi.warn { border-left-color: #C98A00; }
.kpi .label { color: #5B6B7F; font-size: .98rem; font-weight: 500; }
.kpi .value { color: #16202E; font-size: 2.15rem; font-weight: 700; line-height: 1.25; margin: .1rem 0 .15rem; letter-spacing: -0.01em; }
.kpi.mini .value { font-size: 1.7rem; }
.kpi .sub { color: #5B6B7F; font-size: .92rem; min-height: 1.3rem; }
.chip { display: inline-block; padding: 1px 9px; border-radius: 999px; font-size: .88rem; font-weight: 600; margin-right: 6px; }
.chip.good { background: #E3F4EC; color: #14744B; } .chip.bad { background: #FBE7E4; color: #B3342A; }
.chip.flat { background: #EEF1F5; color: #5B6B7F; }
.panel-title { font-size: 1.18rem; font-weight: 650; color: #16202E; margin-bottom: .1rem; }
.panel-sub { color: #5B6B7F; font-size: .95rem; margin-bottom: .6rem; }
.hl { background: #fff; border: 1px solid #E6EBF1; border-radius: 12px; padding: 14px 22px; margin-bottom: 1.2rem; }
.hl .hl-title { font-size: 1.18rem; font-weight: 650; margin-bottom: .4rem; }
.hl ul { list-style: none; margin: 0; padding: 0; }
.hl li { position: relative; padding: 5px 0 5px 22px; font-size: 1.03rem; line-height: 1.5; color: #16202E; }
.hl li::before { content: ""; position: absolute; left: 2px; top: 13px; width: 10px; height: 10px; border-radius: 50%; background: #0E7C86; }
.hl li.warn::before { background: #D9483B; } .hl li.good::before { background: #1E8E5A; } .hl li.info::before { background: #8A94A6; }
.best { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 1.2rem 2.4rem;
        background: #fff; border: 1px solid #E6EBF1; border-left: 5px solid #1E8E5A; border-radius: 12px;
        padding: 16px 22px; margin-bottom: 1rem; }
.best .label { color: #5B6B7F; font-size: .98rem; font-weight: 500; }
.best .name { color: #16202E; font-size: 1.75rem; font-weight: 700; letter-spacing: -0.01em; line-height: 1.3; }
.best .cat { color: #5B6B7F; font-size: .95rem; }
.best .stats { display: flex; flex-wrap: wrap; gap: 1.2rem 2.4rem; }
.best .num { color: #16202E; font-size: 1.5rem; font-weight: 700; line-height: 1.3; }
.best .lbl { color: #5B6B7F; font-size: .9rem; }
[data-testid="stVerticalBlockBorderWrapper"] { background: #fff; border-radius: 12px; }
.stTabs [data-baseweb="tab-list"] { gap: 1.6rem; }
.stTabs [data-baseweb="tab"] p { font-size: 1.08rem; font-weight: 600; }
[data-testid="stSidebar"] { border-right: 1px solid #E6EBF1; }
</style>
""", unsafe_allow_html=True)


# ------------------------------------------------------------------ helpers
def esc(x: object) -> str:
    return html.escape(str(x))


def card(label: str, value: str, sub: str = "", chip: str = "", tone: str = "", mini: bool = False) -> str:
    return (f'<div class="kpi {tone} {"mini" if mini else ""}"><div class="label">{esc(label)}</div>'
            f'<div class="value">{esc(value)}</div><div class="sub">{chip}{sub}</div></div>')


def change_chip(new: float, old: float | None, higher_is_better: bool = True) -> str:
    ch_ = analytics.pct_change(new, old) if old is not None else None
    if ch_ is None:
        return ""
    if abs(ch_) < 0.0005:
        return '<span class="chip flat">No change</span> vs previous period'
    good = (ch_ > 0) == higher_is_better
    return (f'<span class="chip {"good" if good else "bad"}">{"▲" if ch_ > 0 else "▼"} {abs(ch_) * 100:.1f}%</span>'
            ' vs previous period')


def points_chip(new: float, old: float | None, higher_is_better: bool = False) -> str:
    if old is None:
        return ""
    d = (new - old) * 100
    if abs(d) < 0.05:
        return '<span class="chip flat">No change</span> vs previous period'
    good = (d > 0) == higher_is_better
    return (f'<span class="chip {"good" if good else "bad"}">{"▲" if d > 0 else "▼"} {abs(d):.1f} pts</span>'
            ' vs previous period')


def panel(title: str, subtitle: str = ""):
    box = st.container(border=True)
    box.markdown(f'<div class="panel-title">{esc(title)}</div><div class="panel-sub">{esc(subtitle)}</div>',
                 unsafe_allow_html=True)
    return box


@st.cache_data(show_spinner="Reading and checking your data…")
def load_and_clean(content: bytes, filename: str, as_of: str) -> analytics.CleanResult:
    return analytics.clean(analytics.load_table(io.BytesIO(content), filename), today=pd.Timestamp(as_of))


@st.cache_data(show_spinner="Preparing the Excel report…")
def make_report(_valid, _k, _res, freq: str, source: str, cache_key: tuple) -> bytes:
    return build_report(_valid, _k, _res, freq, source)


def welcome() -> None:
    st.markdown('<h1 class="page-title">Sales dashboard</h1>'
                '<div class="page-sub">Upload an order export to see sales, orders, cancellations, customers and data quality.</div>',
                unsafe_allow_html=True)
    with panel("What your file needs", "One row per product in an order. Column names are matched automatically."):
        st.markdown("**Required:** order ID, order date, product name, quantity, unit price, order status")
        st.markdown("**Optional (unlock more charts):** customer ID or email, customer name, category, discount %, "
                    "cancellation reason, payment method, city")
        st.dataframe(pd.DataFrame({
            "order_id": ["ORD-1001", "ORD-1002"], "order_date": ["2026-12-01", "2026-12-02"],
            "customer_id": ["C1001", "C1002"], "product_name": ["Yoga Mat", "Air Fryer 4L"],
            "category": ["Sports & Fitness", "Home & Kitchen"], "quantity": [1, 1], "unit_price": [999, 5499],
            "order_status": ["Delivered", "Cancelled"], "cancellation_reason": ["", "Delayed delivery"]}),
            hide_index=True, width="stretch")
        st.caption("Not sure? Switch the sidebar to “Sample files” to explore the dashboard right away.")


# ------------------------------------------------------------------ sidebar: data source
with st.sidebar:
    st.markdown("## Sales dashboard")
    source = st.radio("Data source", ["Sample files", "Upload a file"])
    content, filename, as_of = None, "", pd.Timestamp.today().normalize()
    if source == "Sample files":
        samples = sorted(p for p in SAMPLE_DIR.glob("*") if p.suffix.lower() in {".csv", ".xlsx"})
        if samples:
            pick = st.selectbox("Sample file", samples, format_func=lambda p: p.name)
            content, filename, as_of = pick.read_bytes(), pick.name, SAMPLE_AS_OF
        else:
            st.warning("No sample files found. Run `python generate_dummy_data.py` first.")
    else:
        up = st.file_uploader("CSV or Excel file", type=["csv", "xlsx", "xlsm"])
        if up is not None:
            content, filename = up.getvalue(), up.name

if content is None:
    welcome()
    st.stop()

try:
    res = load_and_clean(content, filename, str(as_of.date()))
except analytics.DataFormatError as exc:
    st.error(str(exc))
    st.stop()

if res.valid.empty:
    st.error("Every row in this file failed the data checks, so there is nothing to chart. "
             "Open the details below to see why.")
    st.dataframe(res.issue_counts, hide_index=True)
    st.stop()

# ------------------------------------------------------------------ sidebar: filters & display
dmin, dmax = res.valid["order_date"].min().date(), res.valid["order_date"].max().date()
with st.sidebar:
    st.markdown("#### Filters")
    picked = st.date_input("Date range", value=(dmin, dmax), min_value=dmin, max_value=dmax, key=f"dates_{filename}")
    if not (isinstance(picked, (tuple, list)) and len(picked) == 2):
        st.info("Pick an end date to continue.")
        st.stop()
    start, end = pd.Timestamp(picked[0]), pd.Timestamp(picked[1])
    cats = sorted(res.valid["category"].unique())
    sel = cats
    if res.has.get("category"):
        sel = st.multiselect("Categories", cats, default=cats, key=f"cats_{filename}")
        if not sel:
            st.warning("Select at least one category.")
            st.stop()
    sel_prods: list[str] = []
    sel_custs: list[str] = []
    cat_df = res.valid[res.valid["category"].isin(sel)]
    sel_prods = st.multiselect("Products", sorted(cat_df["product_name"].unique()), placeholder="All products",
                               key=f"prods_{filename}_{hash(tuple(sel))}")
    if res.has.get("customer_id"):
        cust_names = res.valid.drop_duplicates("customer_id").set_index("customer_id")["customer_name"]
        sel_custs = st.multiselect(
            "Customer ID", sorted(cust_names.index), placeholder="All customers (type an ID to search)",
            format_func=lambda i: f"{i}  ({cust_names[i]})" if str(cust_names[i]) != str(i) else str(i),
            key=f"custs_{filename}")
    st.markdown("#### Display")
    symbol = st.selectbox("Currency symbol", ["₹", "$", "€", "£"])
    style = "indian" if st.radio("Large numbers", ["Lakh / Crore", "Thousand / Million"]) == "Lakh / Crore" else "international"

def format_money(value: float) -> str:
    """Format a monetary value using the dashboard's selected currency and scale."""
    return analytics.money(value, symbol, style)


def format_money_labels(values: pd.Series) -> list[str]:
    """Create compact labels for chart values using the selected number scale."""
    maximum = float(values.max()) if not values.empty else 0.0
    divisor, suffix = analytics.choose_unit(maximum, style)

    if divisor > 1:
        return [f"{symbol}{value / divisor:,.1f}{suffix}" for value in values]

    return [f"{symbol}{value:,.0f}" for value in values]

in_cats = res.valid[res.valid["category"].isin(sel)]
if sel_prods:
    in_cats = in_cats[in_cats["product_name"].isin(sel_prods)]
if sel_custs:
    in_cats = in_cats[in_cats["customer_id"].isin(sel_custs)]
valid_f = in_cats[(in_cats["order_date"] >= start) & (in_cats["order_date"] <= end)]
if valid_f.empty:
    st.warning("No orders match these filters. Try a wider date range, or clear the product or customer filter.")
    st.stop()

k = analytics.kpis(valid_f)
prev = analytics.previous_period(in_cats, start, end)
pk = analytics.kpis(prev) if prev is not None else None
auto_freq = analytics.pick_freq(start, end)

with st.sidebar:
    st.markdown("#### Export")
    st.download_button("Download Excel summary", make_report(valid_f, k, res, auto_freq, filename,
                       (filename, str(start), str(end), tuple(sel), tuple(sel_prods), tuple(sel_custs))), file_name=f"sales_summary_{end:%Y%m%d}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")

# ------------------------------------------------------------------ header + highlights
active = []
if sel_prods:
    active.append(f"{len(sel_prods)} product{'s' if len(sel_prods) > 1 else ''}")
if sel_custs:
    active.append(f"{len(sel_custs)} customer{'s' if len(sel_custs) > 1 else ''}")
filters_note = f"Filtered to {' and '.join(active)}. " if active else ""
st.markdown(f'<h1 class="page-title">Sales performance</h1><div class="page-sub">'
            f'{start:%d %b %Y} to {end:%d %b %Y}, from {esc(filename)}. '
            f'{filters_note}{"Changes compare with the " + str((end - start).days + 1) + " days before." if pk else ""}</div>',
            unsafe_allow_html=True)

hl = analytics.build_highlights(valid_f, k, pk, res, symbol, style)
st.markdown('<div class="hl"><div class="hl-title">What stands out</div><ul>'
            + "".join(f'<li class="{t}">{esc(s)}</li>' for t, s in hl) + "</ul></div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ best-selling product
bs = analytics.best_selling(valid_f)
if bs is not None:
    share = bs["revenue"] / k["net"] if k["net"] else 0
    st.markdown(
        f'<div class="best"><div><div class="label">Best-selling product (most units sold)</div>'
        f'<div class="name">{esc(bs["product_name"])}</div>'
        f'<div class="cat">{esc(bs["category"]) if res.has.get("category") else ""}</div></div>'
        f'<div class="stats">'
        f'<div><div class="num">{bs["units"]:,.0f}</div><div class="lbl">units sold</div></div>'
        f'<div><div class="num">{format_money(bs["revenue"])}</div><div class="lbl">net revenue</div></div>'
        f'<div><div class="num">{bs["orders"]:,.0f}</div><div class="lbl">orders</div></div>'
        f'<div><div class="num">{analytics.pct(share, 0)}</div><div class="lbl">of all net revenue</div></div>'
        f'</div></div>', unsafe_allow_html=True)

# ------------------------------------------------------------------ KPI cards
c = st.columns(4)
c[0].markdown(card("Net revenue", format_money(k["net"]), "excludes cancelled and returned" if not pk else "",
                   change_chip(k["net"], pk["net"] if pk else None)), unsafe_allow_html=True)
c[1].markdown(card("Orders placed", f"{k['orders']:,.0f}", f"{k['net_orders']:,.0f} counted in revenue" if not pk else "",
                   change_chip(k["orders"], pk["orders"] if pk else None)), unsafe_allow_html=True)
c[2].markdown(card("Average order value", format_money(k["aov"]), "per order" if not pk else "",
                   change_chip(k["aov"], pk["aov"] if pk else None)), unsafe_allow_html=True)
c[3].markdown(card("Customers who bought", f"{k['customers']:,.0f}", "unique buyers" if not pk else "",
                   change_chip(k["customers"], pk["customers"] if pk else None)), unsafe_allow_html=True)
st.write("")
c = st.columns(4)
c[0].markdown(card("Cancellation rate", analytics.pct(k["cancel_rate"]), f"{k['cancelled_orders']:,.0f} orders cancelled" if not pk else "",
                   points_chip(k["cancel_rate"], pk["cancel_rate"] if pk else None),
                   tone="alert" if k["cancel_rate"] >= 0.12 else ""), unsafe_allow_html=True)
c[1].markdown(card("Sales lost to cancellations", format_money(k["cancelled_value"]),
                   f"{analytics.pct(k['cancelled_value'] / k['gross']) if k['gross'] else '0%'} of gross sales"), unsafe_allow_html=True)
c[2].markdown(card("Returned orders", f"{k['returned_orders']:,.0f}", f"{analytics.pct(k['return_rate'])} of orders, worth {format_money(k['returned_value'])}"),
              unsafe_allow_html=True)
c[3].markdown(card("Invalid records", f"{res.invalid_rows:,}", f"{analytics.pct(res.invalid_pct)} of {res.total_rows:,} rows excluded",
                   tone="warn" if res.invalid_pct > 0.03 else ""), unsafe_allow_html=True)
st.write("")

t_over, t_prod, t_cust, t_canc, t_dq = st.tabs(["Overview", "Products", "Customers", "Cancellations", "Data quality"])

# ------------------------------------------------------------------ Overview
with t_over:
    box = panel("Net revenue over time", "Sales from orders that were not cancelled or returned. Hover a bar for order counts.")
    labels = ["Daily", "Weekly", "Monthly"]
    codes = ["D", "W", "M"]
    with box:
        pick = st.radio("View by", labels, index=codes.index(auto_freq), horizontal=True, key=f"freq_{auto_freq}",
                        label_visibility="collapsed")
        freq = codes[labels.index(pick)]
        trend = analytics.sales_trend(valid_f, freq)
        st.plotly_chart(charts.trend_bar(trend, freq, symbol, style), width="stretch", config=PLOT_CFG)
    left, right = st.columns([3, 2])
    with left:
        if res.has.get("category"):
            with panel("Sales by category", "Net revenue per product category."):
                cs_ = analytics.category_sales(valid_f)
                st.plotly_chart(
                    charts.hbar(
                        cs_["category"],
                        cs_["revenue"],
                        format_money_labels(cs_["revenue"]),
                    ),
                    width="stretch",
                    config=PLOT_CFG,
                )
        else:
            with panel("Sales by category"):
                st.info("Add a category column to your file to see this chart.")
    with right:
        with panel("Order status", "Share of all orders placed in this period."):
            st.plotly_chart(charts.donut(analytics.status_breakdown(valid_f)), width="stretch", config=PLOT_CFG)

# ------------------------------------------------------------------ Products
with t_prod:
    prods = analytics.product_table(valid_f)
    with panel("Top 10 products", "Ranked by net revenue or by units sold. Cancelled and returned orders are excluded."):
        by = st.radio("Rank by", ["Revenue", "Units sold"], horizontal=True, label_visibility="collapsed")
        if by == "Revenue":
            top = prods.sort_values("revenue", ascending=False).head(10)
            st.plotly_chart(
                charts.hbar(
                    top["product_name"],
                    top["revenue"],
                    format_money_labels(top["revenue"]),
                ),
                width="stretch",
                config=PLOT_CFG,
            )
        else:
            top = prods.sort_values("units", ascending=False).head(10)
            st.plotly_chart(charts.hbar(top["product_name"], top["units"], [f"{int(v):,} units" for v in top["units"]]),
                            width="stretch", config=PLOT_CFG)
    with panel("All products", "Click a column heading to sort."):
        show = prods.rename(columns={"product_name": "Product", "category": "Category", "revenue": "Net revenue",
                                     "units": "Units sold", "orders": "Orders", "cancel_rate": "Cancellation rate"})
        show = show[["Product", "Category", "Net revenue", "Units sold", "Orders", "Cancellation rate"]]
        if not res.has.get("category"):
            show = show.drop(columns="Category")
        st.dataframe(show.style.format({"Net revenue": lambda v: f"{symbol}{v:,.0f}", "Units sold": "{:,.0f}",
                                        "Orders": "{:,.0f}", "Cancellation rate": "{:.1%}"}),
                     hide_index=True, width="stretch", height=430)
    with st.expander("Slow sellers and products customers cancel most"):
        l, r = st.columns(2)
        slow = prods[prods["revenue"] > 0].sort_values("revenue").head(5)
        l.markdown("**Lowest net revenue**")
        l.dataframe(slow[["product_name", "revenue", "units"]].rename(columns={"product_name": "Product", "revenue": "Net revenue", "units": "Units"})
                    .style.format({"Net revenue": lambda v: f"{symbol}{v:,.0f}", "Units": "{:,.0f}"}), hide_index=True, width="stretch")
        hc = prods[prods["placed"] >= 20].sort_values("cancel_rate", ascending=False).head(5)
        r.markdown("**Highest cancellation rate** (products with 20+ orders)")
        r.dataframe(hc[["product_name", "cancel_rate", "placed"]].rename(columns={"product_name": "Product", "cancel_rate": "Cancellation rate", "placed": "Orders"})
                    .style.format({"Cancellation rate": "{:.1%}", "Orders": "{:,.0f}"}), hide_index=True, width="stretch")

# ------------------------------------------------------------------ Customers
with t_cust:
    if not res.has.get("customer_id"):
        st.info("Add a customer ID or customer email column to your file to see customer insights.")
    else:
        cust = analytics.customer_table(valid_f)
        cs = analytics.customer_summary(cust)
        cols = st.columns(4)
        cols[0].markdown(card("Customers who bought", f"{cs['customers']:,.0f}", mini=True), unsafe_allow_html=True)
        cols[1].markdown(card("Repeat customers", analytics.pct(cs["repeat_rate"], 0), "bought 2 or more times", mini=True), unsafe_allow_html=True)
        cols[2].markdown(card("Average spend per customer", format_money(cs["avg_spend"]), f"{cs['avg_orders']:.1f} orders each", mini=True), unsafe_allow_html=True)
        cols[3].markdown(card("Top 10% of customers", analytics.pct(cs["top10_share"], 0), "of net revenue", mini=True), unsafe_allow_html=True)
        st.write("")
        l, r = st.columns([3, 2])
        with l:
            with panel("Top 10 customers by spend", "Net revenue from each customer."):
                top = cust.head(10)
                names = [
                    f"{name} ({customer_id})" if name != customer_id else str(name)
                    for name, customer_id in zip(top["customer"], top["customer_id"])
                ]
                st.plotly_chart(
                    charts.hbar(names, top["spend"], format_money_labels(top["spend"])),
                    width="stretch",
                    config=PLOT_CFG,
                )
        with r:
            with panel("How often customers buy", "Number of customers by orders placed."):
                f = analytics.purchase_frequency(cust)
                st.plotly_chart(charts.count_columns(f["bucket"], f["customers"]), width="stretch", config=PLOT_CFG)
        if res.has.get("city"):
            with panel("Sales by city", "Top 10 cities by net revenue."):
                cy = analytics.city_sales(valid_f).head(10)
                st.plotly_chart(
                    charts.hbar(cy["city"], cy["revenue"], format_money_labels(cy["revenue"])),
                    width="stretch",
                    config=PLOT_CFG,
                )
        with st.expander("See the top 25 customers"):
            tbl = cust.head(25).rename(columns={"customer_id": "Customer ID", "customer": "Name", "orders": "Orders", "spend": "Total spend",
                                                "avg_order": "Average order", "last_order": "Last order", "city": "City"})
            cols_show = [c_ for c_ in ["Customer ID", "Name", "Orders", "Total spend", "Average order", "Last order", "City"] if c_ in tbl]
            st.dataframe(tbl[cols_show].style.format({"Total spend": lambda v: f"{symbol}{v:,.0f}", "Average order": lambda v: f"{symbol}{v:,.0f}",
                                                      "Last order": lambda v: f"{v:%d %b %Y}"}), hide_index=True, width="stretch")

# ------------------------------------------------------------------ Cancellations
with t_canc:
    cols = st.columns(3)
    cols[0].markdown(card("Orders cancelled", f"{k['cancelled_orders']:,.0f}", f"of {k['orders']:,.0f} placed", mini=True), unsafe_allow_html=True)
    cols[1].markdown(card("Cancellation rate", analytics.pct(k["cancel_rate"]), tone="alert" if k["cancel_rate"] >= 0.12 else "", mini=True), unsafe_allow_html=True)
    cols[2].markdown(card("Sales lost", format_money(k["cancelled_value"]), "value of cancelled orders", mini=True), unsafe_allow_html=True)
    st.write("")
    if k["cancelled_orders"] == 0:
        st.success("No cancelled orders in this period.")
    else:
        l, r = st.columns(2)
        with l:
            with panel("Why orders are cancelled", "Number of cancelled orders by reason."):
                rs = analytics.cancellation_reasons(valid_f)
                if res.has.get("cancellation_reason") and not (len(rs) == 1 and rs.iloc[0]["reason"] == "Not given"):
                    share = rs["orders"] / rs["orders"].sum()
                    cols_ = [charts.RED if i == 0 else "#E8A39D" for i in range(len(rs))]
                    st.plotly_chart(charts.hbar(rs["reason"], rs["orders"], [f"{n:,} ({s:.0%})" for n, s in zip(rs["orders"], share)], colors=cols_),
                                    width="stretch", config=PLOT_CFG)
                else:
                    st.info("Add a cancellation reason column to your file to see this chart.")
        with r:
            with panel("Cancellation rate by category", "Share of orders cancelled in each category."):
                if res.has.get("category"):
                    cc = analytics.cancellation_by_category(valid_f)
                    cols_ = [charts.RED if i == 0 else "#E8A39D" for i in range(len(cc))]
                    st.plotly_chart(charts.hbar(cc["category"], cc["rate"], [f"{r_:.1%}  ({int(n)} of {int(p)})" for r_, n, p in zip(cc["rate"], cc["cancelled"], cc["placed"])],
                                            colors=cols_), width="stretch", config=PLOT_CFG)
                else:
                    st.info("Add a category column to your file to see this chart.")
        span = (end - start).days + 1
        cfreq = "D" if span <= 14 else ("W" if span <= 200 else "M")
        with panel("Cancellation rate over time", "Share of orders cancelled, by " + {"D": "day", "W": "week", "M": "month"}[cfreq] + ". The dashed line is the period average."):
            st.plotly_chart(charts.rate_line(analytics.cancellation_trend(valid_f, cfreq), k["cancel_rate"], cfreq), width="stretch", config=PLOT_CFG)

# ------------------------------------------------------------------ Data quality
with t_dq:
    cols = st.columns(3)
    cols[0].markdown(card("Rows in file", f"{res.total_rows:,}", mini=True), unsafe_allow_html=True)
    cols[1].markdown(card("Rows used in the dashboard", f"{res.total_rows - res.invalid_rows:,}", mini=True), unsafe_allow_html=True)
    cols[2].markdown(card("Rows excluded", f"{res.invalid_rows:,}", f"{analytics.pct(res.invalid_pct)} of the file",
                          tone="warn" if res.invalid_pct > 0.03 else "", mini=True), unsafe_allow_html=True)
    st.caption("Data-quality figures cover the whole file and ignore the date, category, product and customer filters, because rows with bad dates cannot be filtered.")
    if res.invalid_rows == 0:
        st.success("Every row passed the checks.")
    else:
        iss = res.issue_counts
        with panel("What is wrong with the excluded rows", "A row can have more than one problem."):
            st.plotly_chart(charts.hbar(iss["issue"], iss["rows"], [f"{n:,}" for n in iss["rows"]], color=charts.AMBER),
                            width="stretch", config=PLOT_CFG)
        with panel("Excluded rows", "“Row” is the line number in your original file (the header is row 1)."):
            inv = res.invalid
            keep = [c_ for c_ in ["source_row", "issues", "order_id", "order_date", "customer_id", "product_name", "quantity", "unit_price", "order_status"] if c_ in inv]
            st.dataframe(inv[keep].rename(columns={"source_row": "Row", "issues": "Problems"}), hide_index=True, width="stretch", height=360)
            st.download_button("Download excluded rows (CSV)", inv.to_csv(index=False).encode("utf-8"),
                               file_name="excluded_rows.csv", mime="text/csv")
    with st.expander("How your columns were matched"):
        st.dataframe(pd.DataFrame({"Used as": list(res.mapping.keys()), "Your column": list(res.mapping.values())}), hide_index=True)
    with st.expander("How the numbers are calculated"):
        st.markdown("""
- **Gross sales:** value of every valid order placed, whatever its status.
- **Net revenue:** gross sales minus **Cancelled** and **Returned** orders. Pending and Shipped orders are included.
- **Order value:** quantity × unit price, less the discount %.
- **Orders:** unique order IDs. If an order has several statuses, its first row decides.
- **Customers who bought:** unique customers with at least one non-cancelled, non-returned order.
- **Repeat customers:** customers with 2 or more such orders in the selected period.
- **Changes vs previous period:** compared with the same number of days immediately before the selected range, when the file covers it.
- **Excluded rows:** missing or unreadable values, zero or negative quantity or price, dates in the future, unknown statuses, and exact duplicates.
""")
