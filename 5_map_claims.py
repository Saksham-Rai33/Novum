import json
import os
import re
import time
from pathlib import Path
import pandas as pd
from google import genai
from sqlalchemy import create_engine

engine = create_engine(f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres")
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
product = open("product.txt").read()

elements = pd.read_sql("""
SELECT e.publication_number, e.claim_no, e.element_no, e.text
FROM claim_elements e
JOIN top_patents t ON t.publication_number = e.publication_number
ORDER BY e.publication_number, e.claim_no, e.element_no
""", engine)

CACHE = Path("cache.json")
cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
rows = []

for (pub, claim_no), claim in elements.groupby(["publication_number", "claim_no"], sort=False):
    key = f"{pub}|{claim_no}"
    if key not in cache:
        numbered = "\n".join(f"{n}. {text}" for n, text in zip(claim["element_no"], claim["text"]))
        prompt = f"""Product description:
{product}

Elements of one patent claim:
{numbered}

For each element, decide if it is present in the product. Mark "present" only if the description clearly shows every part of the element, even when it is worded differently. If the element has a specific detail that the description does not show, or the description shows only part of the element, mark it "unclear".Mark "absent" ONLY if the description explicitly says the product lacks the element or does the opposite (for example, the description says the device has no electrodes and the element requires electrodes). The description being silent or not mentioning the element is NOT absent: mark it "unclear".
Reply with only a JSON list, one object per element in the same order:
[{{"element": 1, "verdict": "present" or "absent" or "unclear", "evidence": "exact quote from the product description, or empty"}}]

If you mark "absent", the evidence must be the exact quote that states the product lacks the element. If you cannot quote such a statement, the verdict must be "unclear"."""
        reply = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt, config={"temperature": 0})
        cache[key] = json.loads(re.search(r"\[.*\]", reply.text, re.S).group())
        CACHE.write_text(json.dumps(cache))
        time.sleep(4)
    for element, result in zip(claim.itertuples(), cache[key]):
        rows.append([pub, claim_no, element.element_no, element.text, result["verdict"], result["evidence"]])

pd.DataFrame(rows, columns=["publication_number", "claim_no", "element_no", "element", "verdict", "evidence"]).to_sql("claim_chart", engine, if_exists="replace", index=False)