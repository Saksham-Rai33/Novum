import os
import subprocess
import sys
import pandas as pd
from sqlalchemy import create_engine

if len(sys.argv) == 1:
    for script in ["1_load_data.py", "2_parse_claims.py", "3_legal_filter.py", "4_retrieve.py", "5_map_claims.py", "6_score_risk.py"]:
        print(f"Running {script}")
        subprocess.run([sys.executable, script], check=True)

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")

risk = pd.read_sql("SELECT publication_number, LEFT(title, 45) AS title, years_left, score, risk FROM risk ORDER BY score DESC", engine)
print(risk.to_string(index=False))

top = risk["publication_number"].iloc[0]
chart = pd.read_sql(f"SELECT claim_no, element_no, verdict, LEFT(element, 70) AS element, LEFT(evidence, 50) AS evidence FROM claim_chart WHERE publication_number = '{top}'", engine)
print(f"\nClaim chart for {top}\n")
print(chart.to_string(index=False))
print("\nTriage aid only. Not legal advice. Attorney review required.")