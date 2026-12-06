import os
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")

df = pd.read_sql("SELECT * FROM patents WHERE RIGHT(publication_number, 2) IN ('B1', 'B2')", engine)
df["years_left"] = ((df["filing_date"] + pd.DateOffset(years=20) - pd.Timestamp.today()).dt.days / 365.25).round(1)
df[df["years_left"] > 0].to_sql("active_patents", engine, if_exists="replace", index=False)