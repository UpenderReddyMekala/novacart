from pathlib import Path

import pandas as pd

batch_folder = Path(__file__).resolve().parent.parent
findings = []


def record(filename, check, count):
    findings.append({
        "file": filename,
        "check": check,
        "count": int(count),
    })


for filename, id_column in [
    ("orders.csv", "order_id"),
    ("feedback.csv", "feedback_id"),
]:
    file_path = batch_folder / "data" / "raw" / filename
    records = pd.read_csv(file_path, dtype="string")
    unique_rows = records.drop_duplicates()

    record(filename, "Delivered rows", len(records))
    record(filename, "Extra identical rows", records.duplicated().sum())
    record(filename, "Rows after identical deduplication", len(unique_rows))
    record(filename, "Missing record IDs", unique_rows[id_column].isna().sum())

    conflicting = (
        unique_rows[id_column].notna()
        & unique_rows[id_column].duplicated(keep=False)
    )
    record(filename, "Rows with conflicting IDs", conflicting.sum())

    for column in records.columns:
        missing = (
            unique_rows[column].isna()
            | unique_rows[column].str.strip().eq("").fillna(False)
        )
        record(filename, f"Missing or blank: {column}", missing.sum())

    print(f"\n{filename} columns:")
    print(records.columns.tolist())

    if filename == "orders.csv":
        amount = unique_rows["order_total_usd"]
        normalized = amount.str.strip().str.replace(
            r"^\$", "", regex=True
        )
        numeric = pd.to_numeric(normalized, errors="coerce")

        record(filename, "Amounts with dollar prefix",
               amount.str.strip().str.startswith("$").sum())
        record(filename, "Amounts unreadable after normalization",
               (amount.notna() & numeric.isna()).sum())

        print("\nEmail opt-in values:")
        print(unique_rows["email_opt_in"].value_counts(dropna=False))

    else:
        tickets = unique_rows["type"].eq("ticket")
        record(filename, "Tickets with ratings",
               (tickets & unique_rows["rating"].notna()).sum())
        record(filename, "Tickets missing response time",
               (tickets & unique_rows["first_response_minutes"].isna()).sum())
        record(filename, "Feedback with edge whitespace",
               unique_rows["text"].ne(unique_rows["text"].str.strip()).sum())

report = pd.DataFrame(findings)
report_folder = batch_folder / "reports"
report_folder.mkdir(parents=True, exist_ok=True)

report.to_csv(report_folder / "inspection_report.csv", index=False)

print("\nInspection results:")
print(report.to_string(index=False))
print("\nSaved: batches/batch_002/reports/inspection_report.csv")


orders = pd.read_csv(
    batch_folder / "data/raw/orders.csv",
    dtype="string",
).drop_duplicates()

feedback = pd.read_csv(
    batch_folder / "data/raw/feedback.csv",
    dtype="string",
).drop_duplicates()

print("\nCategory checks:")

for records, columns in [
    (orders, ["order_status", "customer_region", "email_opt_in"]),
    (feedback, ["type", "contact_channel", "rating"]),
]:
    for column in columns:
        print(f"\n{column}:")
        print(records[column].map(
            lambda value: "<MISSING>" if pd.isna(value) else repr(value)
        ).value_counts().to_string())

print("\nDate format checks:")

for records, columns in [
    (orders, ["order_date", "signup_date"]),
    (feedback, ["feedback_date"]),
]:
    for column in columns:
        patterns = records[column].str.replace(r"\d", "D", regex=True)
        print(f"\n{column}:")
        print(patterns.value_counts(dropna=False).to_string())






orders = pd.read_csv(
    batch_folder / "data/raw/orders.csv", dtype="string"
).drop_duplicates()

feedback = pd.read_csv(
    batch_folder / "data/raw/feedback.csv", dtype="string"
).drop_duplicates()

print("\nCategory checks:")

for records, columns in [
    (orders, ["order_status", "customer_region", "email_opt_in"]),
    (feedback, ["type", "contact_channel", "rating"]),
]:
    for column in columns:
        print(f"\n{column}:")
        print(records[column].map(
            lambda value: "<MISSING>" if pd.isna(value) else repr(value)
        ).value_counts().to_string())

print("\nDate format checks:")

for records, columns in [
    (orders, ["order_date", "signup_date"]),
    (feedback, ["feedback_date"]),
]:
    for column in columns:
        patterns = records[column].str.replace(r"\d", "D", regex=True)
        print(f"\n{column}:")
        print(patterns.value_counts(dropna=False).to_string())