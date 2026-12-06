"""Copy the dashboard's result tables from the local Postgres to a hosted database.

Usage (after `python run_pipeline.py`):
    set CLOUD_DATABASE_URL=postgresql://user:password@host/dbname?sslmode=require
    python sync_to_cloud.py

Only the tables the dashboard reads are copied, and the raw claims text is left out.
The four tables are replaced in the target database.
"""
import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

cloud_url = os.environ.get("CLOUD_DATABASE_URL")
if not cloud_url:
    sys.exit("Set CLOUD_DATABASE_URL to the hosted database connection string first.")
if cloud_url.startswith(("postgres://", "postgresql://")):
    cloud_url = "postgresql+psycopg2://" + cloud_url.split("://", 1)[1]

local = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")
cloud = create_engine(cloud_url, pool_pre_ping=True)

tables = {
    "risk": "SELECT publication_number, title, years_left, claim_score, score, risk FROM risk",
    "claim_chart": "SELECT publication_number, claim_no, element_no, element, verdict, evidence FROM claim_chart",
    "active_patents": "SELECT publication_number, title, assignee, abstract, filing_date, grant_date, years_left FROM active_patents",
}

print(f"Target host: {cloud.url.host}  database: {cloud.url.database}")
for name, sql in tables.items():
    df = pd.read_sql(sql, local)
    df.to_sql(name, cloud, if_exists="replace", index=False, chunksize=500)
    print(f"  {name}: {len(df)} rows")

product = Path("product.txt").read_text(encoding="utf-8") if Path("product.txt").exists() else ""
pd.DataFrame({"description": [product]}).to_sql("product", cloud, if_exists="replace", index=False)
print(f"  product: {len(product)} characters")
print("Done.")
