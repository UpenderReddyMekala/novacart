from pathlib import Path

import pandas as pd

batch_folder = Path(__file__).resolve().parent.parent
output_folder = batch_folder / "data/clean"
report_folder = batch_folder / "reports"

output_folder.mkdir(parents=True, exist_ok=True)
report_folder.mkdir(parents=True, exist_ok=True)

changes = []


def record(issue, count, action):
    changes.append({
        "issue": issue,
        "affected_rows": int(count),
        "action": action,
    })


def parse_dates(values):
    parsed = pd.Series(
        pd.NaT, index=values.index, dtype="datetime64[ns, UTC]"
    )

    for date_format in [
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
        "%m/%d/%Y %H:%M:%S",
    ]:
        candidate = pd.to_datetime(
            values,
            format=date_format,
            errors="coerce",
            utc=True,
        )
        parsed = parsed.fillna(candidate)

    if parsed.isna().any():
        raise ValueError("Missing or unreadable date found.")

    return parsed


orders = pd.read_csv(
    batch_folder / "data/raw/orders.csv", dtype="string"
)
feedback = pd.read_csv(
    batch_folder / "data/raw/feedback.csv", dtype="string"
)

for filename, records in [
    ("orders", orders),
    ("feedback", feedback),
]:
    record(
        f"{filename}: identical duplicates",
        records.duplicated().sum(),
        "Keep one identical copy",
    )

orders = orders.drop_duplicates().copy()
feedback = feedback.drop_duplicates().copy()

for records, key in [
    (orders, "order_id"),
    (feedback, "feedback_id"),
]:
    if records[key].fillna("").str.strip().eq("").any():
        raise ValueError(f"Missing {key}")
    if records[key].duplicated().any():
        raise ValueError(f"Conflicting {key}")

# Standardize the renamed amount column for existing consumers.
if "order_amount" in orders.columns:
    raise ValueError("Both amount column names are present; review required.")

record(
    "order_total_usd renamed",
    len(orders),
    "Use order_amount to maintain the existing output schema",
)
orders = orders.rename(columns={"order_total_usd": "order_amount"})

for column, standardized in [
    ("order_status", orders["order_status"].str.strip().str.lower()),
    ("customer_region", orders["customer_region"].str.strip().str.title()),
]:
    record(
        f"{column}: formatting",
        orders[column].ne(standardized).sum(),
        "Standardize spaces and capitalization",
    )
    orders[column] = standardized

amount = orders["order_amount"].str.strip().str.replace(
    r"^\$", "", regex=True
)
record(
    "order_amount: formatting",
    orders["order_amount"].ne(amount).sum(),
    "Remove leading dollar symbol and convert to number",
)
orders["order_amount"] = pd.to_numeric(amount, errors="raise")

for column in ["discount_amount", "items"]:
    orders[column] = pd.to_numeric(orders[column], errors="raise")

for column in [
    "is_first_order",
    "was_returned",
    "was_late",
    "reordered_within_90d",
]:
    if not orders[column].dropna().isin(["0", "1"]).all():
        raise ValueError(f"Unexpected value in {column}")
    orders[column] = orders[column].astype("Int64")

consent = orders["email_opt_in"].str.strip().str.lower()
if not consent.isin(["true", "false"]).all():
    raise ValueError("Unknown email_opt_in value; do not infer consent.")

orders["email_opt_in"] = consent.map(
    {"true": True, "false": False}
).astype("boolean")

for records, columns in [
    (orders, ["order_date", "signup_date"]),
    (feedback, ["feedback_date"]),
]:
    for column in columns:
        records[column] = parse_dates(records[column])

feedback["rating_original"] = feedback["rating"]
feedback["text_original"] = feedback["text"]

ticket_rating = (
    feedback["type"].eq("ticket")
    & feedback["rating"].notna()
)
feedback["rating_cleared"] = ticket_rating

record(
    "Ratings on tickets",
    ticket_rating.sum(),
    "Clear rating; preserve original and flag",
)
feedback.loc[ticket_rating, "rating"] = pd.NA

feedback["rating"] = pd.to_numeric(
    feedback["rating"], errors="raise"
).astype("Int64")

feedback["first_response_minutes"] = pd.to_numeric(
    feedback["first_response_minutes"], errors="raise"
)

trimmed = feedback["text"].str.strip()
record(
    "Feedback edge whitespace",
    feedback["text"].ne(trimmed).sum(),
    "Trim edges; preserve original text",
)
feedback["text"] = trimmed

feedback["customer_absent_from_orders"] = ~feedback["customer_id"].isin(
    orders["customer_id"]
)
feedback["undocumented_channel"] = ~feedback["contact_channel"].isin(
    ["web", "app", "email", "chat", "phone"]
)
feedback["ticket_response_missing"] = (
    feedback["type"].eq("ticket")
    & feedback["first_response_minutes"].isna()
)

for column in [
    "customer_absent_from_orders",
    "undocumented_channel",
    "ticket_response_missing",
]:
    record(column, feedback[column].sum(), "Retain and flag for review")

orders.to_csv(output_folder / "orders_clean.csv", index=False)
feedback.to_csv(output_folder / "feedback_clean.csv", index=False)

pd.DataFrame(changes).to_csv(
    report_folder / "cleaning_report.csv", index=False
)

print(f"Orders cleaned: {len(orders):,}")
print(f"Feedback cleaned: {len(feedback):,}")
print("Cleaning report saved.")
print("Not approved for publication until independent validation passes.")