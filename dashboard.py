import os
import re
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

RISK_LEVELS = ["HIGH", "MEDIUM", "LOW"]
RISK_COLORS = {"HIGH": "#c0392b", "MEDIUM": "#d68910", "LOW": "#1e8449"}
VERDICT_BADGES = {
    "present": ":red-badge[:material/check: Present]",
    "unclear": ":orange-badge[:material/help: Unclear]",
    "absent": ":green-badge[:material/close: Absent]",
}
PRODUCT_PATH = Path(__file__).parent / "product.txt"

st.set_page_config(page_title="Novum patent risk", page_icon=":material/gavel:", layout="wide")


def md_escape(value) -> str:
    """Escape markdown/LaTeX characters so patent text renders literally."""
    return re.sub(r"([\\`*_{}\[\]<>$~#|])", r"\\\1", str(value))


def database_url() -> str | None:
    """DATABASE_URL (env or Streamlit secrets), else the local Postgres used by the pipeline."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        try:
            url = st.secrets.get("DATABASE_URL")
        except Exception:  # no secrets file configured
            url = None
    if not url and os.environ.get("PGPASSWORD"):
        url = f"postgresql+psycopg2://postgres:{os.environ['PGPASSWORD']}@localhost:5432/postgres"
    if url and url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+psycopg2://" + url.split("://", 1)[1]
    return url


@st.cache_resource
def get_engine():
    return create_engine(database_url(), pool_pre_ping=True)


@st.cache_data(ttl="2m", max_entries=20)
def run_query(sql: str, params: dict | None = None) -> pd.DataFrame:
    return pd.read_sql(text(sql), get_engine(), params=params or {})


@st.cache_data(ttl="10m")
def load_product() -> str:
    """product.txt when present (local), otherwise the copy stored in the database (hosted)."""
    if PRODUCT_PATH.exists():
        return PRODUCT_PATH.read_text(encoding="utf-8")
    try:
        stored = run_query("SELECT description FROM product LIMIT 1")
    except SQLAlchemyError:
        return ""
    return str(stored.iat[0, 0]) if not stored.empty else ""


def redacted_reason(exc: Exception) -> str:
    """First line of the driver's message with host, user, password, database and IPs masked."""
    message = str(getattr(exc, "orig", exc)).strip().splitlines()[0][:300] if str(exc).strip() else ""
    try:
        from sqlalchemy.engine import make_url

        parts = make_url(database_url())
        secrets = [parts.password, parts.host, parts.username, parts.database]
    except Exception:
        secrets = []
    for secret in sorted((s for s in secrets if s and len(s) >= 3), key=len, reverse=True):
        message = message.replace(secret, "***")
    return re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b|[0-9a-f:]{8,}", "***", message)


def normalize(value: str) -> str:
    return " ".join(str(value).lower().split()).strip(' ."\'')


# ---------- Page header ----------
st.title("Novum patent risk triage")
st.info("Triage aid only. Not legal advice. Attorney review required.", icon=":material/gavel:")

if not database_url():
    st.error(
        "No database is configured. Set DATABASE_URL (environment variable or Streamlit secret), or set PGPASSWORD to use the local Postgres.",
        icon=":material/error:",
    )
    st.stop()

try:
    risk = run_query("SELECT publication_number, title, years_left, claim_score, score, risk FROM risk ORDER BY score DESC, years_left DESC")
    chart = run_query("SELECT publication_number, claim_no, element_no, element, verdict, evidence FROM claim_chart ORDER BY publication_number, claim_no, element_no")
except SQLAlchemyError as exc:
    st.error(
        f"Could not read the results tables ({type(exc).__name__}). Check that the database is reachable. If it is, run `python run_pipeline.py` and then `python sync_to_cloud.py` to build and publish them.",
        icon=":material/error:",
    )
    reason = redacted_reason(exc)
    if reason:
        st.caption(f"Database said: {md_escape(reason)}")
    st.stop()

if risk.empty:
    st.warning("The risk table is empty. Run `python run_pipeline.py` first.", icon=":material/warning:")
    st.stop()

product_text = load_product()

# ---------- Sidebar ----------
with st.sidebar:
    st.header("Product under review")
    if product_text:
        st.markdown(md_escape(product_text))
    else:
        st.caption("product.txt not found.")

    st.header("Limitations")
    st.markdown(
        "- Years left is filing date + 20 years. It ignores maintenance fees, term adjustments and terminal disclaimers.\n"
        "- The LOW / MEDIUM / HIGH cut-offs (0.3 and 0.6) are uncalibrated.\n"
        "- \"Unclear\" counts as half a match in the score, so HIGH means \"not ruled out\", not \"likely infringing\".\n"
        "- Claim verdicts come from an LLM and can change between runs."
    )
    st.button("Refresh data", icon=":material/refresh:", on_click=st.cache_data.clear)

# ---------- Summary ----------
counts = risk["risk"].value_counts()
with st.container(horizontal=True):
    st.metric("Patents scored", len(risk), border=True)
    for level in RISK_LEVELS:
        st.metric(f"{level.title()} risk", int(counts.get(level, 0)), border=True)

verdict_mix = (
    chart.groupby(["publication_number", "verdict"]).size().unstack(fill_value=0)
    .reindex(columns=["present", "unclear", "absent"], fill_value=0)
    .reindex(risk["publication_number"])
    .fillna(0)
    .reset_index()
)

with st.container(border=True):
    st.subheader("Claim elements by verdict")
    st.caption("Each bar is one patent. Only independent claims are charted.")
    st.bar_chart(
        verdict_mix,
        x="publication_number",
        y=["present", "unclear", "absent"],
        color=["#c0392b", "#d68910", "#1e8449"],
        x_label="Patent",
        y_label="Claim elements",
    )

# ---------- Risk table ----------
with st.container(border=True):
    st.subheader("Risk ranking")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        chosen_levels = st.pills("Risk level", RISK_LEVELS, selection_mode="multi", default=RISK_LEVELS)
        max_years = max(float(risk["years_left"].max()), 1.0)
        min_years = st.slider("Minimum years left", 0.0, max_years, 0.0, step=0.5)

    view = risk[risk["risk"].isin(chosen_levels) & (risk["years_left"] >= min_years)]
    if view.empty:
        st.info("No patents match these filters.")
    else:
        styled = view.style.map(lambda v: f"color: {RISK_COLORS.get(v, 'inherit')}; font-weight: 600", subset=["risk"])
        st.dataframe(
            styled,
            hide_index=True,
            column_config={
                "publication_number": st.column_config.TextColumn("Patent", pinned=True),
                "title": st.column_config.TextColumn("Title", width="large"),
                "years_left": st.column_config.NumberColumn("Years left", format="%.1f"),
                "claim_score": st.column_config.NumberColumn("Best claim", format="%.2f", help="Score of the best-matching independent claim, before the term adjustment."),
                "score": st.column_config.ProgressColumn("Score", min_value=0.0, max_value=1.0, format="%.2f"),
                "risk": st.column_config.TextColumn("Risk"),
            },
        )

# ---------- Patent detail ----------
st.subheader("Patent detail")
label_to_patent = {f"{row.publication_number} · {row.title}": row.publication_number for row in risk.itertuples()}
selected = label_to_patent[st.selectbox("Patent", list(label_to_patent))]

row = risk[risk["publication_number"] == selected].iloc[0]
info = run_query(
    "SELECT assignee, abstract, filing_date, grant_date FROM active_patents WHERE publication_number = :pub",
    {"pub": selected},
)

with st.container(border=True):
    st.markdown(f"**{md_escape(row['title'])}**")
    with st.container(horizontal=True):
        st.metric("Score", f"{row['score']:.2f}", border=True)
        st.metric("Risk", row["risk"], border=True)
        st.metric("Years left", f"{row['years_left']:.1f}", border=True)
        if not info.empty:
            filing = pd.to_datetime(info.at[0, "filing_date"])
            st.metric("Filed", filing.strftime("%b %d, %Y") if pd.notna(filing) else "n/a", border=True)
    if not info.empty:
        assignee = info.at[0, "assignee"]
        if isinstance(assignee, str) and assignee.strip():
            st.caption(f"Assignee: {md_escape(assignee.strip())}")
        abstract = info.at[0, "abstract"]
        if isinstance(abstract, str) and abstract.strip():
            with st.expander("Abstract"):
                st.markdown(md_escape(abstract))

st.markdown("##### Claim chart")
patent_chart = chart[chart["publication_number"] == selected]
if patent_chart.empty:
    st.info("This patent has no claim chart rows.")
else:
    product_norm = normalize(product_text)
    for position, (claim_no, claim) in enumerate(patent_chart.groupby("claim_no", sort=True)):
        tally = claim["verdict"].value_counts()
        summary = ", ".join(f"{int(tally.get(v, 0))} {v}" for v in ("present", "unclear", "absent"))
        with st.expander(f"Claim {claim_no} · {summary}", expanded=position == 0):
            for element in claim.itertuples():
                st.markdown(f"{VERDICT_BADGES.get(element.verdict, element.verdict)} **{element.element_no}.** {md_escape(element.element)}")
                evidence = element.evidence if isinstance(element.evidence, str) else ""
                if evidence.strip():
                    if normalize(evidence) in product_norm:
                        st.caption(f"Evidence: \"{md_escape(evidence.strip())}\"")
                    else:
                        st.caption(f":material/warning: Evidence (not a verbatim quote from the product description): \"{md_escape(evidence.strip())}\"")
