# Novum

Patent infringement triage for a product description. It ranks patents against `product.txt`, charts each claim element with Gemini, and scores risk. Triage aid only, not legal advice.

## Setup
- Python 3.12 and a local Postgres on `localhost:5432` (user `postgres`, database `postgres`).
- `pip install -r requirements-pipeline.txt` (the dashboard alone needs only `requirements.txt`)
- Environment variables:
  - `PGPASSWORD`: password for the Postgres `postgres` user.
  - `GEMINI_API_KEY`: key for the Gemini API (used by step 5).

## Run
- `python run_pipeline.py` runs all six steps, then prints the risk table and the claim chart for the top patent.
- `python run_pipeline.py x` skips the steps and only prints the report from the existing tables. Any extra argument does this.

## Dashboard
- `streamlit run dashboard.py` opens a read-only dashboard on the tables the pipeline writes: risk summary, filterable ranking, and a per-patent claim chart.
- It makes no Gemini calls and does not run the pipeline. Run `python run_pipeline.py` first, then use "Refresh data" in the sidebar (results are cached for 2 minutes).

## Deploy the dashboard (Streamlit Community Cloud + Neon Postgres)
The hosted app only reads four result tables, so the pipeline keeps running locally. You do the account steps. Nothing here publishes automatically.

1. **Hosted database.** Create a Postgres database (for example on Neon). Keep two connection strings: an owner one for syncing and a read-only one for the dashboard. As the owner, run once:
   ```sql
   CREATE ROLE dashboard_reader LOGIN PASSWORD '<choose one>';
   GRANT USAGE ON SCHEMA public TO dashboard_reader;
   ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO dashboard_reader;
   ```
   The default-privileges line matters because each sync drops and recreates the tables.
2. **Publish the results.** After `python run_pipeline.py`, in a terminal:
   ```
   set CLOUD_DATABASE_URL=postgresql://<owner>:<password>@<host>/<db>?sslmode=require
   python sync_to_cloud.py
   ```
   This copies `risk`, `claim_chart`, `active_patents` (without the raw claims text) and the product description. Rerun both steps whenever you rerun the pipeline.
3. **Code on GitHub.** Push this folder to a private GitHub repository. `.gitignore` already leaves out `product.txt`, `patents.csv`, `*.xlsx`, caches, `scratch/` and `.streamlit/secrets.toml`.
4. **Create the app** at share.streamlit.io: pick the repo, main file `dashboard.py`, Python 3.12. Under Advanced settings, Secrets, paste the line from `.streamlit/secrets.toml.example` with the read-only connection string.
5. **Restrict viewers.** In the app's Share settings, limit viewing to specific people. The page shows the product description and the patent analysis, so do not leave it public.

`requirements.txt` holds only what the dashboard needs, so the cloud build skips torch. Use `pip install -r requirements-pipeline.txt` to run the pipeline locally.

## Steps
1. `1_load_data.py`: loads `patents.csv` into table `patents`.
2. `2_parse_claims.py`: splits claims and independent-claim elements. Patents with no claims text are skipped and counted.
3. `3_legal_filter.py`: keeps B1/B2 patents still in force (filing date + 20 years).
4. `4_retrieve.py`: BM25 + embedding ranking against `product.txt`, top 10.
5. `5_map_claims.py`: Gemini claim chart for independent claims. Results are cached in `cache.json`; delete it to force fresh API calls.
6. `6_score_risk.py`: risk score from claim chart and years left.

`scratch/` holds exploration scripts and is not part of the pipeline.
