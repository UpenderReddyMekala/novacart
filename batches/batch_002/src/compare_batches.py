from pathlib import Path

import pandas as pd

batch_folder = Path(__file__).resolve().parent.parent
previous_batch = batch_folder.parent / "batch_001"
results = []


def record(dataset, metric, count):
    results.append({
        "dataset": dataset,
        "metric": metric,
        "count": int(count),
    })


for dataset, key in [
    ("orders", "order_id"),
    ("feedback", "feedback_id"),
]:
    old = pd.read_csv(
        previous_batch / f"data/clean/{dataset}_clean.csv",
        dtype="string",
    )
    new = pd.read_csv(
        batch_folder / f"data/clean/{dataset}_clean.csv",
        dtype="string",
    )

    if not old[key].is_unique or not new[key].is_unique:
        raise ValueError(f"Duplicate IDs in {dataset}")

    old_ids = set(old[key])
    new_ids = set(new[key])

    record(dataset, "Previous rows", len(old))
    record(dataset, "Current rows", len(new))
    record(dataset, "New IDs", len(new_ids - old_ids))
    record(dataset, "Previous IDs absent", len(old_ids - new_ids))

    if dataset == "orders":
        shared = old.merge(
            new,
            on=key,
            suffixes=("_old", "_new"),
            validate="one_to_one",
        )

        old_outcome = shared["reordered_within_90d_old"]
        new_outcome = shared["reordered_within_90d_new"]

        record(
            dataset,
            "Unknown outcomes now known",
            (old_outcome.isna() & new_outcome.notna()).sum(),
        )
        record(
            dataset,
            "Known outcomes now unknown",
            (old_outcome.notna() & new_outcome.isna()).sum(),
        )
        record(
            dataset,
            "Known outcomes changed",
            (
                old_outcome.notna()
                & new_outcome.notna()
                & old_outcome.ne(new_outcome)
            ).sum(),
        )

report = pd.DataFrame(results)
report.to_csv(
    batch_folder / "reports/batch_comparison.csv",
    index=False,
)

print(report.to_string(index=False))