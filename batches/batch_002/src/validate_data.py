from pathlib import Path

import pandas as pd

batch_folder = Path(__file__).resolve().parent.parent

orders = pd.read_csv(
    batch_folder / "data/clean/orders_clean.csv", dtype="string"
)
feedback = pd.read_csv(
    batch_folder / "data/clean/feedback_clean.csv", dtype="string"
)

results = []


def check(name, passed):
    results.append({"check": name, "passed": bool(passed)})


for filename, records, key in [
    ("orders", orders, "order_id"),
    ("feedback", feedback, "feedback_id"),
]:
    raw = pd.read_csv(
        batch_folder / f"data/raw/{filename}.csv", dtype="string"
    )
    unique_raw = raw.drop_duplicates()

    check(f"{filename}: row count reconciles", len(records) == len(unique_raw))
    check(f"{filename}: IDs present",
          records[key].fillna("").str.strip().ne("").all())
    check(f"{filename}: IDs unique", records[key].is_unique)
    check(f"{filename}: original IDs retained",
          set(records[key]) == set(unique_raw[key]))
    check(f"{filename}: customer IDs present",
          records["customer_id"].fillna("").str.strip().ne("").all())

check("Output uses order_amount", "order_amount" in orders.columns)
check("Source amount name removed", "order_total_usd" not in orders.columns)

check(
    "Order statuses valid",
    orders["order_status"].isin(
        ["completed", "cancelled", "returned", "shipped", "placed"]
    ).all(),
)
check(
    "Regions valid",
    orders["customer_region"].isin(
        ["Northeast", "Southeast", "Midwest", "Southwest", "West"]
    ).all(),
)
check(
    "Email consent valid and present",
    orders["email_opt_in"].isin(["True", "False"]).all(),
)

for column in [
    "is_first_order", "was_returned", "was_late", "reordered_within_90d"
]:
    check(
        f"{column}: binary or missing",
        orders[column].dropna().isin(["0", "1"]).all(),
    )

raw_orders = pd.read_csv(
    batch_folder / "data/raw/orders.csv", dtype="string"
).drop_duplicates()

comparison = raw_orders.merge(
    orders,
    on="order_id",
    suffixes=("_raw", "_clean"),
    validate="one_to_one",
)

for column in ["was_late", "reordered_within_90d"]:
    check(
        f"{column}: unknown values preserved",
        comparison[f"{column}_raw"].isna().eq(
            comparison[f"{column}_clean"].isna()
        ).all(),
    )

for column in ["order_amount", "discount_amount", "items"]:
    numbers = pd.to_numeric(orders[column], errors="coerce")
    check(f"{column}: numeric and present", numbers.notna().all())
    check(f"{column}: non-negative", numbers.ge(0).all())

items = pd.to_numeric(orders["items"], errors="coerce")
check("Items: positive whole numbers",
      (items.gt(0) & items.mod(1).eq(0)).all())

order_dates = pd.to_datetime(
    orders["order_date"], errors="coerce", utc=True
)
signup_dates = pd.to_datetime(
    orders["signup_date"], errors="coerce", utc=True
)
feedback_dates = pd.to_datetime(
    feedback["feedback_date"], errors="coerce", utc=True
)

check("Order dates readable", order_dates.notna().all())
check("Signup dates readable", signup_dates.notna().all())
check("Feedback dates readable", feedback_dates.notna().all())
check("Orders on or after signup", order_dates.ge(signup_dates).all())

customer_details = orders.assign(signup_parsed=signup_dates).groupby(
    "customer_id"
).agg(
    signup_count=("signup_parsed", "nunique"),
    region_count=("customer_region", "nunique"),
)
check("Customer signup dates consistent",
      customer_details["signup_count"].eq(1).all())
check("Customer regions consistent",
      customer_details["region_count"].eq(1).all())

check("Feedback types valid",
      feedback["type"].isin(["review", "ticket"]).all())

reviews = feedback["type"].eq("review")
tickets = feedback["type"].eq("ticket")
ratings = pd.to_numeric(feedback["rating"], errors="coerce")

check(
    "Review ratings: whole numbers from 1 to 5",
    (
        ratings.loc[reviews].between(1, 5)
        & ratings.loc[reviews].mod(1).eq(0)
    ).all(),
)
check("Tickets have no ratings",
      feedback.loc[tickets, "rating"].isna().all())
check("Reviews have no response time",
      feedback.loc[reviews, "first_response_minutes"].isna().all())

response = pd.to_numeric(
    feedback["first_response_minutes"], errors="coerce"
)
present_response = feedback["first_response_minutes"].notna()
check("Present response times numeric and non-negative",
      response.loc[present_response].ge(0).all())

check("Feedback text non-empty",
      feedback["text"].fillna("").str.strip().ne("").all())
check("Feedback edges trimmed",
      feedback["text"].eq(feedback["text"].str.strip()).fillna(False).all())

linked = feedback.merge(
    orders[["order_id", "customer_id", "order_date"]],
    on="order_id",
    how="left",
    suffixes=("_feedback", "_order"),
    indicator=True,
    validate="many_to_one",
)

matched = linked["_merge"].eq("both")

check("Supplied feedback order IDs exist",
      (linked["order_id"].isna() | matched).all())
check(
    "Linked customers match",
    linked.loc[matched, "customer_id_feedback"].eq(
        linked.loc[matched, "customer_id_order"]
    ).all(),
)
check(
    "Linked feedback on or after order",
    (
        pd.to_datetime(
            linked.loc[matched, "feedback_date"], errors="coerce", utc=True
        )
        >= pd.to_datetime(
            linked.loc[matched, "order_date"], errors="coerce", utc=True
        )
    ).all(),
)

report = pd.DataFrame(results)
report.to_csv(
    batch_folder / "reports/validation_report.csv", index=False
)

for result in results:
    status = "PASS" if result["passed"] else "FAIL"
    print(f"{status}: {result['check']}")

print("\nReview items:")
print("Observation date and outcome maturity still need validation.")
print("Undocumented channels and missing ticket responses remain flagged.")
print("Feedback customers absent from orders remain flagged.")

if not report["passed"].all():
    raise SystemExit("\nValidation failed. Do not publish this batch.")

print("\nAll implemented Batch 2 checks passed.")