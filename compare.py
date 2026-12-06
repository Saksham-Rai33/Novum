import json
import pandas as pd

FILE = "Shortlist Labels Human.xlsx"

labels = pd.read_excel(FILE, sheet_name="Element_Level", header=1)
labels["Human_Label"] = labels["Human_Label"].str.lower()
cache = json.load(open("cache_old.json"))

def verdict(v):
    return v["verdict"].lower() if isinstance(v, dict) else v.lower()

rows = []
for (pub, claim_no), group in labels.groupby(["Patent_ID", "Claim_Number"]):
    novum = cache[f"{pub}|{claim_no}"]
    if len(novum) != len(group):
        print("Count differs for", pub, claim_no, len(novum), "verdicts for", len(group), "elements")
    for human, v in zip(group["Human_Label"], novum):
        rows.append((pub, claim_no, human, verdict(v)))
df = pd.DataFrame(rows, columns=["pub", "claim", "human", "novum"])

print("Verdicts compared:", len(df))
print("Element agreement:", (df.human == df.novum).sum(), "of", len(df))
print(pd.crosstab(df.human, df.novum))

hit = ((df.human == "absent") & (df.novum == "absent")).sum()
print("Absent precision:", hit / (df.novum == "absent").sum())
print("Absent recall:", hit / (df.human == "absent").sum())

POINTS = {"present": 1, "unclear": 0.5, "absent": 0}

def claim_score(verdicts):
    if "absent" in list(verdicts):
        return 0
    return sum(POINTS[v] for v in verdicts) / len(verdicts)

claims = df.groupby(["pub", "claim"]).agg(human=("human", claim_score), novum=("novum", claim_score))
patents = claims.groupby("pub").max().round(2)
patents["human_risk"] = pd.cut(patents.human, [-1, 0.3, 0.6, 1], labels=["LOW", "MEDIUM", "HIGH"])
patents["novum_risk"] = pd.cut(patents.novum, [-1, 0.3, 0.6, 1], labels=["LOW", "MEDIUM", "HIGH"])
print(patents)
print("Patent risk agreement:", (patents.human_risk == patents.novum_risk).sum(), "of", len(patents))
