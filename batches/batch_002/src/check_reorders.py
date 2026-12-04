from pathlib import Path

import pandas as pd

batch_folder = Path(__file__).resolve().parent.parent

orders = pd.read_csv(
    batch_folder / "data/clean/orders_clean.csv",
    dtype="string",
)

orders["parsed_date"] = pd.to_datetime(
    orders["order_date"], errors="raise", utc=True
)

purchases = orders.loc[
    orders["order_status"].ne("cancelled")
].sort_values(["customer_id", "parsed_date", "order_id"]).copy()

tied = purchases.duplicated(
    ["customer_id", "parsed_date"], keep=False
)

purchases["next_order_date"] = purchases.groupby(
    "customer_id"
)["parsed_date"].shift(-1)

gap = purchases["next_order_date"] - purchases["parsed_date"]

observed_reorder = (
    gap.gt(pd.Timedelta(0))
    & gap.le(pd.Timedelta(days=90))
)

outcome = purchases["reordered_within_90d"]

zero_with_reorder = outcome.eq("0").fillna(False) & observed_reorder
one_without_reorder = (
    outcome.eq("1").fillna(False) & ~observed_reorder
)

report = pd.DataFrame([
    {
        "check": "Orders sharing customer and timestamp",
        "count": int(tied.sum()),
    },
    {
        "check": "Outcome 0 with observed reorder within 90 days",
        "count": int(zero_with_reorder.sum()),
    },
    {
        "check": "Outcome 1 without observed reorder within 90 days",
        "count": int(one_without_reorder.sum()),
    },
])

report.to_csv(
    batch_folder / "reports/reorder_consistency.csv",
    index=False,
)

print(report.to_string(index=False))
print("\nUnknown outcomes still require observation-date validation.")