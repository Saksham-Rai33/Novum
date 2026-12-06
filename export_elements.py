import os
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")
pd.read_sql("""
SELECT e.publication_number, e.claim_no, e.element_no, e.text
FROM claim_elements e
JOIN top_patents t ON t.publication_number = e.publication_number
ORDER BY e.publication_number, e.claim_no, e.element_no
""", engine).to_csv("shortlist_elements.csv", index=False)