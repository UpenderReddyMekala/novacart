from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="NovaCart Retention",
    page_icon="🛒",
    layout="wide",
)

DATA_FOLDER = (
    Path(__file__).resolve().parent
    / "batches"
    / "batch_002"
    / "data"
    / "clean"
)


@st.cache_data
def load_data(orders_bytes, feedback_bytes):
    import io

    orders = pd.read_csv(io.BytesIO(orders_bytes), dtype="string")
    feedback = pd.read_csv(io.BytesIO(feedback_bytes), dtype="string")

    for records, key in [
        (orders, "order_id"),
        (feedback, "feedback_id"),
    ]:
        if records[key].isna().any() or not records[key].is_unique:
            raise ValueError(f"Missing or duplicate {key}")

    orders["date"] = pd.to_datetime(
        orders["order_date"], errors="raise", utc=True
    )
    orders["amount"] = pd.to_numeric(
        orders["order_amount"], errors="raise"
    )
    orders["outcome"] = pd.to_numeric(
        orders["reordered_within_90d"], errors="raise"
    )

    if not orders["outcome"].dropna().isin([0, 1]).all():
        raise ValueError("Unexpected reorder outcome")

    orders["delivery"] = orders["was_late"].map({
        "0": "On time",
        "1": "Late",
    }).fillna("Unknown")

    orders["return_experience"] = orders["was_returned"].map({
        "0": "No returned item",
        "1": "Any returned item",
    }).fillna("Unknown")

    feedback["rating_number"] = pd.to_numeric(
        feedback["rating"], errors="coerce"
    )
    feedback["feedback_timestamp"] = pd.to_datetime(
        feedback["feedback_date"], errors="raise", utc=True
    )

    reviews = feedback.loc[
        feedback["type"].eq("review")
        & feedback["order_id"].notna()
        & feedback["rating_number"].between(1, 5)
        & feedback["rating_number"].mod(1).eq(0)
    ].copy()

    latest_reviews = (
        reviews.sort_values(["feedback_timestamp", "feedback_id"])
        .drop_duplicates("order_id", keep="last")
    )

    latest_reviews["rating_group"] = latest_reviews["rating_number"].map(
        {1: "Low (1–2)", 2: "Low (1–2)", 3: "Neutral (3)",
         4: "High (4–5)", 5: "High (4–5)"}
    )

    orders = orders.merge(
        latest_reviews[["order_id", "rating_group"]],
        on="order_id",
        how="left",
        validate="one_to_one",
    )

    orders["rating_group"] = orders["rating_group"].fillna(
        "No valid review"
    )
    orders["month"] = orders["date"].dt.strftime("%Y-%m")

    return orders, feedback


def summarize(records, column):
    summary = records.groupby(column, dropna=False).agg(
        orders=("order_id", "size"),
        known_outcomes=("outcome", "count"),
        reordered_orders=("outcome", "sum"),
    )

    summary["unknown_outcomes"] = (
        summary["orders"] - summary["known_outcomes"]
    )
    denominator = summary["known_outcomes"].replace(0, float("nan"))
    summary["reorder_rate_pct"] = (
        100 * summary["reordered_orders"] / denominator
    ).round(2)

    return summary


def display_comparison(records, column, title):
    st.subheader(title)
    summary = summarize(records, column)
    st.bar_chart(summary[["reorder_rate_pct"]])
    st.dataframe(summary, use_container_width=True)


st.title("🛒 NovaCart — Customer Retention")
st.caption("Local Batch 2 cleaned data • Exploratory analysis")

try:
    orders, feedback = load_data(
        (DATA_FOLDER / "orders_clean.csv").read_bytes(),
        (DATA_FOLDER / "feedback_clean.csv").read_bytes(),
    )
except Exception as error:
    st.error(f"Could not load the cleaned files: {error}")
    st.info(f"Expected folder: {DATA_FOLDER}")
    st.stop()

st.caption(
    f"Loaded {len(orders):,} orders and {len(feedback):,} feedback records. "
    f"Order coverage: {orders['date'].min():%Y-%m-%d} "
    f"to {orders['date'].max():%Y-%m-%d}."
)

st.sidebar.header("Filters")
if st.sidebar.button("Reset filters"):
    for widget_key in ["dates", "regions", "categories", "delivery"]:
        st.session_state.pop(widget_key, None)
    st.rerun()

date_range = st.sidebar.date_input(
    "Order dates — UTC",
    value=(orders["date"].min().date(), orders["date"].max().date()),
    min_value=orders["date"].min().date(),
    max_value=orders["date"].max().date(),
    key="dates",
)

regions = sorted(orders["customer_region"].dropna().unique().tolist())
categories = sorted(orders["main_category"].dropna().unique().tolist())

selected_regions = st.sidebar.multiselect(
    "Regions", regions, default=regions, key="regions"
)
selected_categories = st.sidebar.multiselect(
    "Product categories", categories, default=categories, key="categories"
)
selected_delivery = st.sidebar.multiselect(
    "Delivery experience",
    ["On time", "Late", "Unknown"],
    default=["On time", "Late", "Unknown"],
    key="delivery",
)

if len(date_range) != 2:
    st.info("Select both a start date and an end date.")
    st.stop()

filtered = orders.loc[
    orders["date"].dt.date.between(*date_range)
    & orders["customer_region"].isin(selected_regions)
    & orders["main_category"].isin(selected_categories)
    & orders["delivery"].isin(selected_delivery)
].copy()

if filtered.empty:
    st.warning("No orders match these filters.")
    st.stop()

eligible = filtered.loc[
    filtered["order_status"].isin(["completed", "returned"])
]
known = eligible.loc[eligible["outcome"].isin([0, 1])]
rate = known["outcome"].mean() * 100 if not known.empty else None

st.caption(
    "Filters apply to order-based metrics below. "
    "The feedback quality section covers the entire loaded feedback file."
)

first, second, third, fourth = st.columns(4)
first.metric("Orders", f"{len(filtered):,}")
second.metric("Customers", f"{filtered['customer_id'].nunique():,}")
third.metric(
    "Order amount — all selected statuses",
    f"${filtered['amount'].sum():,.2f}",
)
fourth.metric(
    "90-day reorder rate",
    f"{rate:.2f}%" if rate is not None else "Not available",
)

st.write(
    f"**Completed/returned orders:** {len(eligible):,} · "
    f"**Known outcomes:** {len(known):,} · "
    f"**Unknown outcomes:** {eligible['outcome'].isna().sum():,}"
)

overview, experience, segments, quality = st.tabs(
    ["Monthly trend", "Customer experience", "Segments", "Data quality"]
)

with overview:
    monthly = summarize(eligible, "month")
    st.line_chart(monthly[["reorder_rate_pct"]])
    st.dataframe(monthly, use_container_width=True)

with experience:
    display_comparison(
        eligible, "rating_group", "Reorder rate by review rating"
    )
    display_comparison(
        eligible, "delivery", "Reorder rate by delivery experience"
    )
    display_comparison(
        eligible, "return_experience", "Reorder rate by returned items"
    )

with segments:
    display_comparison(eligible, "customer_region", "Region comparison")
    display_comparison(eligible, "main_category", "Category comparison")

    st.download_button(
        "Download filtered orders",
        data=filtered.to_csv(index=False).encode("utf-8"),
        file_name="novacart_filtered_orders.csv",
        mime="text/csv",
    )

with quality:
    st.subheader("Selected orders")
    st.write(
        "Missing delivery indicator:",
        int(filtered["was_late"].isna().sum()),
    )

    st.write("Order status compared with the return flag")
    st.dataframe(
        pd.crosstab(
            filtered["order_status"],
            filtered["was_returned"].fillna("Unknown"),
        ),
        use_container_width=True,
    )
    st.info(
        "A completed order with a return flag is preserved. "
        "Full versus partial returns cannot be established from these fields."
    )

    st.subheader("All loaded feedback — not filtered")
    st.write(
        "Undocumented channel rows:",
        int((~feedback["contact_channel"].isin(
            ["web", "app", "email", "chat", "phone"]
        )).sum()),
    )
    st.write(
        "Tickets without response times:",
        int((
            feedback["type"].eq("ticket")
            & feedback["first_response_minutes"].isna()
        ).sum()),
    )
    st.write(
        "Feedback customers absent from orders:",
        int((~feedback["customer_id"].isin(orders["customer_id"])).sum()),
    )

with st.expander("Metric definitions and limitations"):
    st.write(
        """
        - Reorder rates use completed and returned orders with known
          outcomes of 0 or 1. Unknown outcomes are excluded from the
          denominator and counted separately.
        - These are order-level rates, not customer churn predictions.
        - Ratings use the latest valid review per order, with feedback ID
          breaking timestamp ties. Review selection occurs before filters.
        - One review per order prevents order amounts from being duplicated.
        - Order amount is not net revenue after refunds.
        - Associations do not prove causation. Compare sample sizes.
        - The observation date remains unconfirmed; no maturity cutoff
          is inferred from today's date or the latest order date.
        """
    )