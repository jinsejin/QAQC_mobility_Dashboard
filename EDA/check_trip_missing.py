"""Check missing values in every Trip CSV. Requires pandas."""

import argparse
import csv
from pathlib import Path

import pandas as pd


DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "Measurement Data"
MISSING_MARKERS = {"", "na", "n/a", "nan", "null", "none", "<na>"}
HEADER_ALIASES = {"Velocity [km/h]]]": "Velocity [km/h]"}


def check_trip_missing(data_dir=DATA_DIR):
    """Return one row per trip and sensor column found in any trip."""
    paths = sorted(Path(data_dir).glob("Trip*.csv"))
    if not paths:
        raise FileNotFoundError(f"No Trip CSV files found in {data_dir}")

    trip_profiles = {}
    all_columns = {}
    for path in paths:
        with path.open(encoding="latin1", newline="") as file:
            header = next(csv.reader(file, delimiter=";"))
        columns = [HEADER_ALIASES.get(name, name) for name in header]
        if len(set(columns)) != len(columns):
            raise ValueError(f"Duplicate column names in {path.name}")

        # Read as strings so pandas does not convert text to missing values first.
        data = pd.read_csv(
            path, sep=";", encoding="latin1", dtype=str, keep_default_na=False,
            header=0, names=range(len(columns)), index_col=False,
        )
        data.columns = columns
        counts = {}
        for column in columns:
            values = data[column].astype("string").fillna("").str.strip()
            missing = values.str.lower().isin(MISSING_MARKERS)
            numeric = pd.to_numeric(values.mask(missing), errors="coerce")
            counts[column] = (int(missing.sum()), int((~missing & numeric.isna()).sum()))
        trip_profiles[path.stem] = (len(data), counts)
        all_columns.update(dict.fromkeys(columns))

    records = []
    for trip, (row_count, counts) in trip_profiles.items():
        for column in all_columns:
            present = column in counts
            missing, non_numeric = counts.get(column, (None, None))
            records.append({
                "trip": trip,
                "column": column,
                "column_present": present,
                "row_count": row_count,
                "missing_count": missing,
                "missing_pct": 100 * missing / row_count if present and row_count else None,
                "non_numeric_count": non_numeric,
            })
    report = pd.DataFrame(records)
    return report.astype({"missing_count": "Int64", "non_numeric_count": "Int64"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--csv", type=Path, help="Optional path for the full report")
    args = parser.parse_args()
    report = check_trip_missing(args.data_dir)
    summary = (
        report.assign(column_absent=~report["column_present"])
        .groupby("trip", sort=False)
        .agg(
            rows=("row_count", "first"),
            absent_columns=("column_absent", "sum"),
            missing_cells=("missing_count", "sum"),
            non_numeric_cells=("non_numeric_count", "sum"),
        )
    )
    print(summary.to_string())
    present = report[report["column_present"]]
    print(f"Trips: {len(summary)} | Rows: {summary['rows'].sum():,}")
    print(
        f"Missing cells: {present['missing_count'].sum():,} | "
        f"Non-numeric cells: {present['non_numeric_count'].sum():,}"
    )
    if args.csv:
        report.to_csv(args.csv, index=False, encoding="utf-8-sig")
        print(f"Report written to {args.csv}")


if __name__ == "__main__":
    main()

