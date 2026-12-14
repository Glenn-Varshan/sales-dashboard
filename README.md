# Sales Dashboard for Leadership

Drop in an order export (CSV or Excel) and get a clean, one-screen-at-a-time dashboard covering
**sales, order counts, cancellations, invalid data, customer purchases and top products**.

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

It opens at http://localhost:8501. Use **Sample files** in the sidebar to explore immediately, or
**Upload a file** to use your own data.

## What leadership sees

| Area | Contents |
|---|---|
| **What stands out** | 5-7 plain-English sentences generated from the data (revenue change, top product, cancellation hot-spots, data issues) |
| **Best-selling product** | Its own card: product, units sold, net revenue, orders and share of revenue |
| **KPI cards** | Net revenue, orders, average order value, customers, cancellation rate, sales lost, returns, invalid records. Arrows show change vs the previous equal-length period |
| **Overview** | Revenue over time (daily/weekly/monthly), sales by category, order-status split |
| **Products** | Top 10 by revenue or units, full sortable table, slow sellers, highest-cancellation products |
| **Customers** | Repeat rate, top 10% revenue share, top 10 customers, purchase frequency, sales by city |
| **Cancellations** | Reasons, rate by category, rate over time |
| **Data quality** | Why rows were excluded, the exact rows (downloadable), how columns were matched, how numbers are calculated |

The sidebar filters by date, category, individual products and customer IDs (leave them empty for everything; type to search), currency symbol, Lakh/Crore vs Thousand/Million formatting,
and **Download Excel summary** (a formatted multi-sheet workbook of everything on screen).

## Your file format

One row per product line in an order. Column names are matched flexibly (`Order No`, `order_id`, `Qty`,
`quantity`, ...), see `ALIASES` in `analytics.py`.

* **Required:** order ID, order date, product name, quantity, unit price, order status
* **Optional:** customer ID/email, customer name, category, discount %, cancellation reason, payment method, city
* **Statuses understood:** Delivered, Shipped, Pending, Cancelled, Returned (plus common synonyms such as Completed, Canceled, Refunded)
* **Excel:** the sheet with the most rows is used, so cover/notes sheets are ignored

### Business rules (also shown in the app)

* Net revenue = value of valid orders minus Cancelled and Returned orders. Order value = qty x price x (1 - discount%).
* A row is excluded if it has: missing order ID / date / product / customer, unreadable date, a future date,
  non-numeric or non-positive quantity or price, discount outside 0-100%, an unknown status, or is an exact duplicate.
* Excluded rows never enter any number, and are listed on the **Data quality** tab with their original row number.

## Sample data

`sample_data/` holds six files (regenerate with `python generate_dummy_data.py`; output is seeded and repeatable):

| File | Use it to show |
|---|---|
| `01_sales_jul_sep_2026_clean.csv` | A clean quarter, zero invalid rows |
| `02_sales_oct_dec_2026_messy.csv` | Typical export problems (~8% rows excluded) |
| `03_sales_h2_2026_full.xlsx` | Half-year Excel file with a Notes sheet to ignore |
| `04_sales_december_2026_alt_columns.xlsx` | Different column names, auto-matched |
| `05_sales_nov_2026_cancellation_spike.csv` | Electronics cancellations spiking on "Delayed delivery" |
| `06_sales_quick_demo_small.csv` | Small and fast for a 2-minute demo |

The sample files treat 14 Dec 2026 as "today" for the future-date check; uploaded files use your computer's date.

## Project layout

```
app.py                  Streamlit UI (layout, cards, tabs)
analytics.py            Loading, column matching, validation, all metrics, highlights (no UI code)
charts.py               Plotly chart builders (large fonts, direct value labels)
report.py               Excel summary export
generate_dummy_data.py  Creates the sample files
tests/test_analytics.py 19 tests covering revenue rules, every validation rule, column matching
.streamlit/config.toml  Theme
```

Run the tests with `python -m pytest tests`.

## Presenting tips

1. Start on `05_...cancellation_spike.csv`: the highlights call out Electronics, then open **Cancellations**.
2. Switch to `02_...messy.csv` and open **Data quality** to show excluded rows and the CSV download.
3. Finish with `03_...full.xlsx` and **Download Excel summary**.
