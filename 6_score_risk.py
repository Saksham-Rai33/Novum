import os
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")
chart = pd.read_sql("SELECT publication_number, claim_no, verdict FROM claim_chart", engine)
patents = pd.read_sql("SELECT publication_number, title, years_left FROM active_patents", engine)

chart["points"] = chart["verdict"].map({"present": 1, "unclear": 0.5, "absent": 0})
claim_score = chart.groupby(["publication_number", "claim_no"])["points"].agg(lambda p: 0 if (p == 0).any() else p.mean())
patent_score = claim_score.groupby("publication_number").max().rename("claim_score").reset_index()

risk = patent_score.merge(patents)
risk["score"] = (risk["claim_score"] * (0.5 + 0.5 * risk["years_left"].clip(upper=10) / 10)).round(2)
risk["risk"] = pd.cut(risk["score"], [-1, 0.3, 0.6, 1], labels=["LOW", "MEDIUM", "HIGH"]).astype(str)
risk.sort_values("score", ascending=False).to_sql("risk", engine, if_exists="replace", index=False)