#!/usr/bin/env python3
"""Clean, convert and merge the order/customer data into an SQLite database.

Usage:
    python3 clean_and_merge.py

Reads:
    data/orders.csv      order_id, customer_id, amount, currency
    data/customers.csv   customer_id, customer_name, region

Writes (to dashboard.db):
    merged_orders    one row per order, joined with customer info and amount_cny
    region_summary   average amount_cny per region
"""

from pathlib import Path

import pandas as pd
import sqlite3

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = BASE_DIR / "dashboard.db"

# Amounts in the source files are expressed in these currencies.
# Values are multiplied by the rate to obtain CNY.
EXCHANGE_RATES = {
    "USD": 6.9,
    "EUR": 7.5,
    "CNY": 1.0,
    "JPY": 0.05,
}


def load_csv(filename, key):
    """Read a CSV file, strip whitespace and drop duplicate rows by `key`."""
    path = DATA_DIR / filename
    frame = pd.read_csv(path, dtype=str)

    # Normalise column names and string values (handles stray spaces).
    frame.columns = [column.strip() for column in frame.columns]
    for column in frame.select_dtypes(include=["object"]).columns:
        frame[column] = frame[column].str.strip()

    # Remove fully duplicated rows first, then keep the first record per key.
    frame = frame.drop_duplicates()
    frame = frame.drop_duplicates(subset=[key], keep="first")
    return frame


def add_amount_cny(orders):
    """Convert `amount` into `amount_cny` using the exchange rates above."""
    orders = orders.copy()
    orders["amount"] = pd.to_numeric(orders["amount"], errors="coerce")
    orders["currency"] = orders["currency"].str.upper()

    unknown = set(orders["currency"].dropna().unique()) - set(EXCHANGE_RATES)
    if unknown:
        raise ValueError("Unsupported currency code(s): {}".format(sorted(unknown)))

    orders["rate"] = orders["currency"].map(EXCHANGE_RATES)
    orders["amount_cny"] = (orders["amount"] * orders["rate"]).round(2)
    return orders.drop(columns=["rate"])


def build_summary(merged):
    """Average amount_cny by region, sorted by region name."""
    summary = (
        merged.groupby("region", as_index=False)["amount_cny"]
        .mean()
        .round(2)
        .rename(columns={"amount_cny": "avg_amount_cny"})
        .sort_values("region")
        .reset_index(drop=True)
    )
    return summary


def write_to_sqlite(merged, summary):
    """Replace the two tables in the SQLite database with fresh data."""
    with sqlite3.connect(DB_PATH) as connection:
        merged.to_sql("merged_orders", connection, if_exists="replace", index=False)
        summary.to_sql("region_summary", connection, if_exists="replace", index=False)


def main():
    customers = load_csv("customers.csv", "customer_id")
    orders = load_csv("orders.csv", "order_id")

    orders = add_amount_cny(orders)

    # Inner join: keep only orders whose customer exists in the customer file.
    merged = orders.merge(
        customers[["customer_id", "customer_name", "region"]],
        on="customer_id",
        how="inner",
    )
    merged = merged[
        ["order_id", "customer_id", "customer_name", "region",
         "amount", "currency", "amount_cny"]
    ].sort_values("order_id").reset_index(drop=True)

    summary = build_summary(merged)
    write_to_sqlite(merged, summary)

    print("Wrote {} orders and {} region summaries to {}".format(
        len(merged), len(summary), DB_PATH.name
    ))
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
