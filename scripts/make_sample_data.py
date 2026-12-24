"""Create a small, deliberately messy demo workbook (different schema from the survey).

Used to demonstrate – and test – that the platform works on a dataset it has
never seen.  Run:  python scripts/make_sample_data.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(7)
N = 1500
OUT = Path(__file__).resolve().parent.parent / "sample_data"


def build() -> pd.DataFrame:
    regions = np.array(["North", "South", "East", "West"])
    categories = np.array(["Electronics", "Clothing", "Home", "Toys", "Sports"])
    dates = pd.to_datetime("2025-01-01") + pd.to_timedelta(rng.integers(0, 365, N), unit="D")
    quantity = rng.integers(1, 12, N).astype(float)
    price = np.round(rng.gamma(4, 25, N), 2)
    df = pd.DataFrame({
        "OrderID": np.arange(10001, 10001 + N),
        "OrderDate": dates.strftime("%Y-%m-%d"),
        "Region": rng.choice(regions, N, p=[.3, .25, .25, .2]),
        "Category": rng.choice(categories, N),
        "CustomerAge": rng.normal(38, 12, N).round(),
        "Quantity": quantity,
        "UnitPrice": price,
        "Discount": rng.choice([0, 0.05, 0.1, 0.2], N),
        "Rating": rng.choice([1, 2, 3, 4, 5], N, p=[.05, .1, .2, .35, .3]).astype(float),
        "Returned": rng.choice(["Yes", "No"], N, p=[.08, .92]),
    })
    df["Revenue"] = (df.Quantity * df.UnitPrice * (1 - df.Discount)).round(2)
    # --- realistic mess ---------------------------------------------------
    df.loc[rng.choice(N, 90, replace=False), "CustomerAge"] = np.nan
    df.loc[rng.choice(N, 60, replace=False), "Rating"] = np.nan
    df.loc[rng.choice(N, 12, replace=False), "CustomerAge"] = rng.choice([-5, 150, 999], 12)
    df.loc[rng.choice(N, 15, replace=False), "UnitPrice"] = df.UnitPrice.max() * 40       # outliers
    df["Region"] = df["Region"].astype(object)
    idx = rng.choice(N, 80, replace=False)
    df.loc[idx[:40], "Region"] = df.loc[idx[:40], "Region"].str.upper()
    df.loc[idx[40:], "Region"] = " " + df.loc[idx[40:], "Region"].str.lower() + " "
    df.loc[rng.choice(N, 25, replace=False), "Category"] = "unknown"
    df["Quantity"] = df["Quantity"].astype(object)
    df.loc[rng.choice(N, 20, replace=False), "Quantity"] = "n/a"
    return pd.concat([df, df.sample(30, random_state=1)], ignore_index=True)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    data = build()
    description = pd.DataFrame({
        "Column": data.columns,
        "Meaning": ["Unique order id", "Date of the order", "Sales region", "Product category",
                    "Customer age in years", "Units sold", "Price per unit", "Discount rate",
                    "Customer rating 1-5", "Was the order returned", "Quantity × price after discount"]})
    questions = pd.DataFrame({"Question": [
        "Which region earns the most revenue?", "Is there a relationship between discount and rating?",
        "Which category has the highest return rate?"]})
    with pd.ExcelWriter(OUT / "retail_sales_demo.xlsx") as writer:
        data.to_excel(writer, sheet_name="Data", index=False)
        description.to_excel(writer, sheet_name="Data description", index=False)
        questions.to_excel(writer, sheet_name="questions for answering", index=False)
    print("written", OUT / "retail_sales_demo.xlsx", data.shape)


if __name__ == "__main__":
    main()
