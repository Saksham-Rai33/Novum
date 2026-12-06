import os
import pandas as pd
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from sqlalchemy import create_engine

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")

query = """
SELECT a.publication_number, a.title, STRING_AGG(c.text, ' ' ORDER BY c.claim_no) AS text
FROM active_patents a
JOIN claims c ON c.publication_number = a.publication_number
WHERE c.is_independent
GROUP BY a.publication_number, a.title  
"""
patents = pd.read_sql(query, engine)
product = open("product.txt").read()

bm25 = BM25Okapi([text.lower().split() for text in patents["text"]])
bm25_scores = pd.Series(bm25.get_scores(product.lower().split()))
bm25_scores = (bm25_scores - bm25_scores.min()) / (bm25_scores.max() - bm25_scores.min())

model = SentenceTransformer("all-MiniLM-L6-v2")
embeddings = model.encode(patents["text"].tolist(), normalize_embeddings=True)
embedding_scores = pd.Series(embeddings @ model.encode(product, normalize_embeddings=True))
embedding_scores = (embedding_scores - embedding_scores.min()) / (embedding_scores.max() - embedding_scores.min())

patents["score"] = 0.5 * bm25_scores + 0.5 * embedding_scores
patents.nlargest(10, "score")[["publication_number", "title", "score"]].to_sql("top_patents", engine, if_exists="replace", index=False)