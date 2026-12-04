from pathlib import Path

import pandas as pd

project = Path(__file__).resolve().parent.parent
clean_folder = project / "data" / "clean"
report_folder = project / "reports"

clean_folder.mkdir(parents=True, exist_ok=True)
report_folder.mkdir(parents=True, exist_ok=True)

orders = pd.read_csv(
    project / "data" / "raw" / "orders.csv", dtype="string"
)
feedback = pd.read_csv(
    project / "data" / "raw" / "feedback.csv", dtype="string"
)

changes = []


def record(issue, count, decision):
    changes.append({
        "issue": issue,
        "affected_rows": int(count),
        "decision": decision,
    })


def parse_dates(values):
    standard = pd.to_datetime(
        values, format="%Y-%m-%d %H:%M:%S",
        errors="coerce", utc=True,
    )
    slash = pd.to_datetime(
        values, format="%m/%d/%Y %H:%M:%S",
        errors="coerce", utc=True,
    )
    iso = pd.to_datetime(
        values, format="%Y-%m-%dT%H:%M:%SZ", errors="coerce", utc=True,
    )
    parsed = standard.fillna(slash).fillna(iso)

    if (values.notna() & parsed.isna()).any():
        raise ValueError("Unrecognized date found; review before exporting.")

    return parsed


record("Duplicate orders", orders.duplicated().sum(), "Keep one identical copy")
record("Duplicate feedback", feedback.duplicated().sum(), "Keep one identical copy")

orders = orders.drop_duplicates().copy()
feedback = feedback.drop_duplicates().copy()

for records, key in [(orders, "order_id"), (feedback, "feedback_id")]:
    if records[key].isna().any() or records[key].duplicated().any():
        raise ValueError(f"Missing or conflicting {key}; review before exporting.")

if "order_total_usd" in orders.columns:
    if "order_amount" in orders.columns:
        raise ValueError("Both amount columns supplied; review required")
    orders = orders.rename(columns={"order_total_usd": "order_amount"})
    record("Amount column renamed", len(orders), "Preserve order_amount output contract")

if "email_opt_in" in orders.columns:
    consent = orders["email_opt_in"].str.strip().str.lower()
    if not consent.isin(["true", "false"]).all():
        raise ValueError("Unknown email consent value")
    orders["email_opt_in"] = consent.map({"true": True, "false": False}).astype("boolean")

standard_status = orders["order_status"].str.strip().str.lower()
record(
    "Order status formatting",
    orders["order_status"].ne(standard_status).sum(),
    "Trim and lowercase",
)
orders["order_status"] = standard_status

standard_region = orders["customer_region"].str.strip().str.title()
record(
    "Region formatting",
    orders["customer_region"].ne(standard_region).sum(),
    "Trim and standardize capitalization",
)
orders["customer_region"] = standard_region

amount_text = orders["order_amount"].str.strip().str.replace(
    r"^\$", "", regex=True
)
record(
    "Order amount formatting",
    orders["order_amount"].ne(amount_text).sum(),
    "Remove leading dollar symbol",
)
orders["order_amount"] = pd.to_numeric(amount_text, errors="raise")

for column in ["discount_amount", "items"]:
    orders[column] = pd.to_numeric(orders[column], errors="raise")

for column in ["is_first_order", "was_returned", "was_late",
               "reordered_within_90d"]:
    if not orders[column].dropna().isin(["0", "1"]).all():
        raise ValueError(f"Unexpected value in {column}")
    orders[column] = orders[column].astype("Int64")

for records, columns in [
    (orders, ["order_date", "signup_date"]),
    (feedback, ["feedback_date"]),
]:
    for column in columns:
        record(
            f"{column} slash format",
            records[column].str.contains("/", regex=False).sum(),
            "Parse month/day/year; export standardized UTC",
        )
        records[column] = parse_dates(records[column])

feedback["rating_original"] = feedback["rating"]
feedback["text_original"] = feedback["text"]

ticket_rating = feedback["type"].eq("ticket") & feedback["rating"].notna()
record(
    "Ratings supplied on tickets",
    ticket_rating.sum(),
    "Clear rating; preserve original and flag",
)
feedback["rating_cleared"] = ticket_rating
feedback.loc[ticket_rating, "rating"] = pd.NA
feedback["rating"] = pd.to_numeric(
    feedback["rating"], errors="raise"
).astype("Int64")

feedback["first_response_minutes"] = pd.to_numeric(
    feedback["first_response_minutes"], errors="raise"
)

trimmed_text = feedback["text"].str.strip()
record(
    "Feedback edge whitespace",
    feedback["text"].ne(trimmed_text).sum(),
    "Trim edges; preserve original text",
)
feedback["text"] = trimmed_text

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
    record(column, feedback[column].sum(), "Keep row and flag for review")

orders.to_csv(clean_folder / "orders_clean.csv", index=False)
feedback.to_csv(clean_folder / "feedback_clean.csv", index=False)
pd.DataFrame(changes).to_csv(
    report_folder / "cleaning_report.csv", index=False
)

print(f"Orders exported: {len(orders):,}")
print(f"Feedback exported: {len(feedback):,}")
print("Cleaning report saved to reports/cleaning_report.csv")
print("Next step: independently validate the exported files.")
