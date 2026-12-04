from pathlib import Path

import pandas as pd

project = Path(__file__).resolve().parent.parent

orders = pd.read_csv(
    project / "data" / "clean" / "orders_clean.csv",
    dtype="string",
)
feedback = pd.read_csv(
    project / "data" / "clean" / "feedback_clean.csv",
    dtype="string",
)

checks = {}


def check(name, passed):
    checks[name] = bool(passed)


for name, records, key in [
    ("Orders", orders, "order_id"),
    ("Feedback", feedback, "feedback_id"),
]:
    check(f"{name}: IDs present", records[key].notna().all())
    check(f"{name}: IDs unique", records[key].is_unique)
    check(f"{name}: customer IDs present", records["customer_id"].notna().all())

for filename, records in [("orders", orders), ("feedback", feedback)]:
    raw = pd.read_csv(
        project / "data" / "raw" / f"{filename}.csv",
        dtype="string",
    )
    check(
        f"{filename}: row count reconciles",
        len(records) == len(raw.drop_duplicates()),
    )

if "email_opt_in" in orders.columns:
    check("Email consent valid", orders["email_opt_in"].isin(["True", "False"]).all())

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

for column in [
    "is_first_order", "was_returned", "was_late", "reordered_within_90d"
]:
    check(
        f"{column}: binary or missing",
        orders[column].dropna().isin(["0", "1"]).all(),
    )

for column in ["order_amount", "discount_amount", "items"]:
    numbers = pd.to_numeric(orders[column], errors="coerce")
    check(f"{column}: numeric and present", numbers.notna().all())
    check(f"{column}: non-negative", numbers.ge(0).all())

items = pd.to_numeric(orders["items"], errors="coerce")
check("Items: positive whole numbers", (items.gt(0) & items.mod(1).eq(0)).all())

order_dates = pd.to_datetime(orders["order_date"], errors="coerce", utc=True)
signup_dates = pd.to_datetime(orders["signup_date"], errors="coerce", utc=True)
feedback_dates = pd.to_datetime(
    feedback["feedback_date"], errors="coerce", utc=True
)

check("Order dates readable", order_dates.notna().all())
check("Signup dates readable", signup_dates.notna().all())
check("Feedback dates readable", feedback_dates.notna().all())
check("Orders on or after signup", order_dates.ge(signup_dates).all())

check("Feedback types valid", feedback["type"].isin(["review", "ticket"]).all())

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
check("Tickets have no ratings", feedback.loc[tickets, "rating"].isna().all())
check(
    "Reviews have no response time",
    feedback.loc[reviews, "first_response_minutes"].isna().all(),
)

response = pd.to_numeric(feedback["first_response_minutes"], errors="coerce")
present_response = feedback["first_response_minutes"].notna()
check(
    "Present response times numeric and non-negative",
    response.loc[present_response].ge(0).all(),
)

check(
    "Feedback text present and non-empty",
    feedback["text"].fillna("").str.strip().ne("").all(),
)
check(
    "Feedback text edges trimmed",
    feedback["text"].eq(feedback["text"].str.strip()).fillna(False).all(),
)

linked = feedback.merge(
    orders[["order_id", "customer_id", "order_date"]],
    on="order_id",
    how="left",
    suffixes=("_feedback", "_order"),
    indicator=True,
    validate="many_to_one",
)

matched = linked["_merge"].eq("both")
check(
    "All supplied order IDs exist",
    (~linked["order_id"].notna() | matched).all(),
)
check(
    "Linked customers match",
    linked.loc[matched, "customer_id_feedback"].eq(
        linked.loc[matched, "customer_id_order"]
    ).all(),
)
check(
    "Linked feedback on or after order",
    (
        pd.to_datetime(linked.loc[matched, "feedback_date"], utc=True)
        >= pd.to_datetime(linked.loc[matched, "order_date"], utc=True)
    ).all(),
)

report = pd.DataFrame([
    {"check": name, "passed": passed}
    for name, passed in checks.items()
])

report.to_csv(project / "reports" / "validation_report.csv", index=False)

for name, passed in checks.items():
    print(f"{'PASS' if passed else 'FAIL'}: {name}")

print("\nOpen review items:")
print("Observation date needed to fully validate unknown reorder outcomes.")
print("Confirm whether email_survey is an accepted review channel.")
print("Retain flagged customers absent from orders and missing ticket responses.")

if not all(checks.values()):
    raise SystemExit("\nValidation failed. Review failures before sharing.")

print("\nAll implemented checks passed.")
