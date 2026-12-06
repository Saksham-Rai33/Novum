import html
import os
import re
import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")
patents = pd.read_sql("SELECT publication_number, claims_text FROM patents", engine)

CLAIM_NUMBER = r"(?m)^\s*(\d+)\s*[.:)]\s+"
TRANSITION = r"\b(?:comprising|comprises|comprise|including|includes|consisting of)\b(?:\s+the\s+steps\s+of)?\s*:?"
LETTER_OR_AND = r"^(?:[a-z]\)|and\b|or\b)\s*"

claim_rows = []
element_rows = []
no_claims_text = []

for _, row in patents.iterrows():
    pub = row["publication_number"]
    if not isinstance(row["claims_text"], str):
        no_claims_text.append(pub)
        continue
    parts = re.split(CLAIM_NUMBER, html.unescape(row["claims_text"]))

    for i in range(1, len(parts), 2):
        number = int(parts[i])
        body = parts[i + 1]

        if re.match(r"\s*\(?cancell?ed", body, re.I):
            continue

        is_independent = not re.search(r"\bclaims?\b", body, re.I)
        claim_rows.append([pub, number, " ".join(body.split()), is_independent])

        if is_independent:
            after = re.split(TRANSITION, body, maxsplit=1)[-1]
            element_no = 0
            for piece in re.split(r"[;\n]", after):
                piece = re.sub(LETTER_OR_AND, "", piece.strip(" ;,."))
                if len(piece) > 3:
                    element_no += 1
                    element_rows.append([pub, number, element_no, piece])

parsed = {row[0] for row in claim_rows}
unparsed = [p for p in patents["publication_number"] if p not in parsed and p not in no_claims_text]
print(f"{len(patents)} patents: {len(parsed)} with parsed claims, {len(no_claims_text)} with no claims text, {len(unparsed)} with claims text but nothing parsed")
if unparsed:
    print("Nothing parsed for (first 5, truncated):", [p[:40] for p in unparsed[:5]])

pd.DataFrame(claim_rows, columns=["publication_number", "claim_no", "text", "is_independent"]).to_sql("claims", engine, if_exists="replace", index=False)
pd.DataFrame(element_rows, columns=["publication_number", "claim_no", "element_no", "text"]).to_sql("claim_elements", engine, if_exists="replace", index=False)