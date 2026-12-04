from pathlib import Path

import pandas as pd

project_folder = Path(__file__).resolve().parent.parent

for filename in ["orders.csv", "feedback.csv"]:
    file_path = project_folder / "data" / "raw" / filename
    dataframe = pd.read_csv(file_path, dtype="string")

    print(f"\nFile: {filename}")
    print(f"Rows: {len(dataframe):,}")
    print(f"Columns: {len(dataframe.columns)}")

    print("\nMissing values per column:")
    print(dataframe.isna().sum().to_string())

    print("\nExtra copies of completely identical rows:")
    print(dataframe.duplicated().sum())

    id_column = "order_id" if filename == "orders.csv" else "feedback_id"

    repeated_ids = (
        dataframe[id_column].notna()
        & dataframe[id_column].duplicated(keep=False)
    )
    print(f"\nRows involved in repeated {id_column} values:")
    print(repeated_ids.sum())

    unique_rows = dataframe.drop_duplicates()

    conflicting_rows = unique_rows[
        unique_rows[id_column].notna()
        & unique_rows[id_column].duplicated(keep=False)
    ]

    print("\nIDs with conflicting records:")
    print(conflicting_rows[id_column].nunique())

    if filename == "orders.csv":
        category_columns = [
            "order_status",
            "main_category",
            "customer_region",
            "is_first_order",
            "was_returned",
            "was_late",
            "reordered_within_90d",
        ]
    else:
        category_columns = ["type", "contact_channel", "rating"]

    print("\nCategory values, excluding identical duplicate rows:")

    for column in category_columns:
        print(f"\n{column}:")
        visible_values = unique_rows[column].map(
            lambda value: "<MISSING>" if pd.isna(value) else repr(value)
        )
        print(visible_values.value_counts().to_string())





feedback = pd.read_csv(
    project_folder / "data" / "raw" / "feedback.csv",
    dtype="string",
).drop_duplicates()

print("\nChannels by feedback type:")
print(pd.crosstab(feedback["type"], feedback["contact_channel"]).to_string())

print("\nMissing fields by feedback type:")
for feedback_type, group in feedback.groupby("type"):
    print(f"\n{feedback_type}: {len(group)} rows")
    print(f"Missing rating: {group['rating'].isna().sum()}")
    print(
        "Missing response time:",
        group["first_response_minutes"].isna().sum(),
    )

numeric_rating = pd.to_numeric(feedback["rating"], errors="coerce")
invalid_rating = feedback["rating"].notna() & (
    numeric_rating.isna()
    | ~numeric_rating.between(1, 5)
    | numeric_rating.mod(1).ne(0)
)

print("\nInvalid ratings by feedback type:")
print(feedback.loc[invalid_rating, "type"].value_counts().to_string())




print("\nNumeric checks, excluding identical duplicates:")

numeric_checks = {
    "orders.csv": ["order_amount", "discount_amount", "items"],
    "feedback.csv": ["first_response_minutes"],
}

for filename, columns in numeric_checks.items():
    records = pd.read_csv(
        project_folder / "data" / "raw" / filename,
        dtype="string",
    ).drop_duplicates()

    print(f"\n{filename}")

    for column in columns:
        numbers = pd.to_numeric(records[column], errors="coerce")
        unreadable = records[column].notna() & numbers.isna()

        print(f"\n{column}:")
        print(f"Non-numeric values: {unreadable.sum()}")
        print(f"Negative values: {(numbers < 0).sum()}")
        print(f"Zero values: {(numbers == 0).sum()}")
        print(f"Minimum: {numbers.min()}")
        print(f"Maximum: {numbers.max()}")

        if column == "items":
            fractional = numbers.notna() & numbers.mod(1).ne(0)
            print(f"Fractional item counts: {fractional.sum()}")



orders = pd.read_csv(
    project_folder / "data" / "raw" / "orders.csv",
    dtype="string",
).drop_duplicates()

numeric_amount = pd.to_numeric(orders["order_amount"], errors="coerce")
invalid_amount = orders["order_amount"].notna() & numeric_amount.isna()

print("\nUnreadable order amount values and counts:")
print(
    orders.loc[invalid_amount, "order_amount"]
    .map(repr)
    .value_counts()
    .head(30)
    .to_string()
)

print("\nExample affected orders:")
print(
    orders.loc[
        invalid_amount,
        ["order_id", "order_amount", "discount_amount", "order_status"],
    ]
    .head(10)
    .to_string(index=False)
)





amount_candidate = orders["order_amount"].str.strip().str.replace(
    r"^\$", "", regex=True
)

parsed_amount = pd.to_numeric(amount_candidate, errors="coerce")

still_invalid = (
    orders["order_amount"].notna()
    & parsed_amount.isna()
)

print("\nOrder amount conversion check:")
print(f"Values changed: {(amount_candidate != orders['order_amount']).sum()}")
print(f"Still unreadable: {still_invalid.sum()}")
print(f"Negative amounts: {(parsed_amount < 0).sum()}")
print(f"Zero amounts: {(parsed_amount == 0).sum()}")
print(f"Minimum: {parsed_amount.min()}")
print(f"Maximum: {parsed_amount.max()}")

if still_invalid.any():
    print("\nRemaining unreadable values:")
    print(
        orders.loc[still_invalid, "order_amount"]
        .value_counts()
        .to_string()
    )



    print("\nDate format inspection:")

date_columns = {
    "orders.csv": ["order_date", "signup_date"],
    "feedback.csv": ["feedback_date"],
}

for filename, columns in date_columns.items():
    records = pd.read_csv(
        project_folder / "data" / "raw" / filename,
        dtype="string",
    ).drop_duplicates()

    print(f"\n{filename}")

    for column in columns:
        values = records[column]
        patterns = values.str.replace(r"\d", "D", regex=True)

        print(f"\n{column} — format counts:")
        print(patterns.value_counts(dropna=False).to_string())

        print("Examples for each format:")
        for pattern in patterns.dropna().unique():
            examples = values.loc[patterns.eq(pattern)].head(3).tolist()
            print(f"{pattern}: {examples}")




def parse_dates(values):
    standard = pd.to_datetime(
        values,
        format="%Y-%m-%d %H:%M:%S",
        errors="coerce",
        utc=True,
    )
    slash = pd.to_datetime(
        values,
        format="%m/%d/%Y %H:%M:%S",
        errors="coerce",
        utc=True,
    )
    return standard.fillna(slash)


print("\nDate conversion checks:")

for filename, columns in date_columns.items():
    records = pd.read_csv(
        project_folder / "data" / "raw" / filename,
        dtype="string",
    ).drop_duplicates()

    print(f"\n{filename}")

    for column in columns:
        parsed = parse_dates(records[column])
        invalid = records[column].notna() & parsed.isna()

        print(f"\n{column}:")
        print(f"Unreadable dates: {invalid.sum()}")
        print(f"Earliest: {parsed.min()}")
        print(f"Latest: {parsed.max()}")

        if invalid.any():
            print(records.loc[invalid, column].head(10).to_string(index=False))

    if filename == "orders.csv":
        order_dates = parse_dates(records["order_date"])
        signup_dates = parse_dates(records["signup_date"])

        print(
            "\nOrders dated before customer signup:",
            (order_dates < signup_dates).sum(),
        )





orders = pd.read_csv(
    project_folder / "data" / "raw" / "orders.csv",
    dtype="string",
).drop_duplicates()

feedback = pd.read_csv(
    project_folder / "data" / "raw" / "feedback.csv",
    dtype="string",
).drop_duplicates()

linked = feedback.merge(
    orders[["order_id", "customer_id", "order_date"]],
    on="order_id",
    how="left",
    suffixes=("_feedback", "_order"),
    indicator=True,
    validate="many_to_one",
)

has_order = linked["order_id"].notna()
matched = linked["_merge"].eq("both")

missing_order = has_order & ~matched

unknown_customer = ~linked["customer_id_feedback"].isin(
    orders["customer_id"]
)

customer_mismatch = matched & (
    linked["customer_id_feedback"] != linked["customer_id_order"]
)

feedback_before_order = matched & (
    parse_dates(linked["feedback_date"])
    < parse_dates(linked["order_date"])
)

print("\nFeedback relationship checks:")
print(f"No order ID supplied: {(~has_order).sum()}")
print(f"Supplied order ID not found: {missing_order.sum()}")
print(f"Customer not found in orders: {unknown_customer.sum()}")
print(f"Customer differs from linked order: {customer_mismatch.sum()}")
print(f"Feedback dated before linked order: {feedback_before_order.sum()}")


unknown_customer_rows = linked.loc[
    unknown_customer,
    [
        "feedback_id",
        "customer_id_feedback",
        "order_id",
        "feedback_date",
        "type",
        "contact_channel",
        "text",
    ],
]

print("\nFeedback customers absent from orders:")
print(
    "Distinct customer IDs:",
    unknown_customer_rows["customer_id_feedback"].nunique(),
)
print(
    "Rows with no order ID:",
    unknown_customer_rows["order_id"].isna().sum(),
)
print("\nFeedback types:")
print(unknown_customer_rows["type"].value_counts().to_string())

print("\nFirst 10 examples:")
print(unknown_customer_rows.head(10).to_string(index=False))





text = feedback["text"]

text_checks = {
    "Leading or trailing whitespace": text.ne(text.str.strip()),
    "Repeated spaces or tabs": text.str.contains(
        r"[ \t]{2,}", regex=True, na=False
    ),
    "HTML-like tags": text.str.contains(
        r"</?[A-Za-z][^>]*>", regex=True, na=False
    ),
    "Unicode replacement character": text.str.contains(
        "\ufffd", regex=False, na=False
    ),
    "Empty or whitespace-only text": text.fillna("").str.strip().eq(""),
}

print("\nFeedback text checks:")

for check_name, mask in text_checks.items():
    print(f"\n{check_name}: {mask.sum()}")

    for value in text.loc[mask].head(3):
        print(repr(value))





        customer_check = orders.assign(
    signup_parsed=parse_dates(orders["signup_date"]),
    region_standard=orders["customer_region"].str.strip().str.title(),
)

customer_summary = customer_check.groupby("customer_id").agg(
    signup_values=("signup_parsed", "nunique"),
    region_values=("region_standard", "nunique"),
)

print("\nCustomer consistency checks:")
print(f"Distinct customers: {len(customer_summary)}")
print(
    "Customers with multiple signup dates:",
    (customer_summary["signup_values"] > 1).sum(),
)
print(
    "Customers with multiple standardized regions:",
    (customer_summary["region_values"] > 1).sum(),
)

inconsistent_ids = customer_summary.index[
    customer_summary["signup_values"].gt(1)
    | customer_summary["region_values"].gt(1)
]

if len(inconsistent_ids) > 0:
    print("\nExamples:")
    print(
        customer_check.loc[
            customer_check["customer_id"].isin(inconsistent_ids),
            ["customer_id", "order_id", "signup_date", "customer_region"],
        ]
        .sort_values(["customer_id", "order_id"])
        .head(15)
        .to_string(index=False)
    )



status = orders["order_status"].str.strip().str.lower()

print("\nReorder outcomes by order status:")
print(
    pd.crosstab(
        status,
        orders["reordered_within_90d"].fillna("<MISSING>"),
    ).to_string()
)

print("\nLate indicators by order status:")
print(
    pd.crosstab(
        status,
        orders["was_late"].fillna("<MISSING>"),
    ).to_string()
)

outcome_summary = pd.DataFrame({
    "order_month": parse_dates(orders["order_date"]).dt.strftime("%Y-%m"),
    "outcome_missing": orders["reordered_within_90d"].isna(),
})

print("\nMissing reorder outcomes by order month:")
print(
    outcome_summary.groupby("order_month").agg(
        total_orders=("outcome_missing", "size"),
        missing_outcomes=("outcome_missing", "sum"),
    ).to_string()
)



purchase_check = orders.assign(
    parsed_order_date=parse_dates(orders["order_date"]),
    standard_status=orders["order_status"].str.strip().str.lower(),
)

purchase_check = purchase_check[
    purchase_check["standard_status"].ne("cancelled")
].sort_values(["customer_id", "parsed_order_date", "order_id"])

purchase_check["next_order_date"] = purchase_check.groupby(
    "customer_id"
)["parsed_order_date"].shift(-1)

gap = (
    purchase_check["next_order_date"]
    - purchase_check["parsed_order_date"]
)

observed_reorder = (
    gap.gt(pd.Timedelta(0))
    & gap.le(pd.Timedelta(days=90))
)

label = purchase_check["reordered_within_90d"]

zero_with_reorder = label.eq("0") & observed_reorder
one_without_reorder = label.eq("1") & ~observed_reorder

print("\nReorder consistency checks:")
print(
    "Outcome 0 but another purchase observed within 90 days:",
    zero_with_reorder.sum(),
)
print(
    "Outcome 1 but no later purchase observed within 90 days:",
    one_without_reorder.sum(),
)
print(
    "Orders sharing a customer and timestamp:",
    purchase_check.duplicated(
        ["customer_id", "parsed_order_date"], keep=False
    ).sum(),
)




trimmed_text = feedback["text"].str.strip()

internal_spacing = trimmed_text.str.contains(
    r"[ \t]{2,}", regex=True, na=False
)

print("\nInternal feedback spacing check:")
print(f"Rows with repeated internal spaces or tabs: {internal_spacing.sum()}")

for value in trimmed_text.loc[internal_spacing].head(5):
    print(repr(value))