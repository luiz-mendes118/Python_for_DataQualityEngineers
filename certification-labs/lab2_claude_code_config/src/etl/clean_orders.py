import pandas as pd


def clean_orders(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna()                      # (sample code with deliberate DQ smells for /dq-review)
    df["amount"] = df["amount"].fillna(0)
    return df.merge(pd.read_csv("customers.csv"), on="customer_id")
