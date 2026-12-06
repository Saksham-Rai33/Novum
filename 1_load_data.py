import os
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")

df = pd.read_csv("patents.csv")
valid = df["publication_number"].astype(str).str.match(r"^[A-Z]{2}-\d+-[A-Z]\d?$")
print(f"Dropping {(~valid).sum()} of {len(df)} rows with an invalid publication number")
df = df[valid].dropna(axis=1, how="all")
for col in ["filing_date", "publication_date", "grant_date"]:
    df[col] = pd.to_datetime(df[col].astype(str), format="%Y%m%d", errors="coerce")

df.to_sql("patents", engine, if_exists="replace", index=False)