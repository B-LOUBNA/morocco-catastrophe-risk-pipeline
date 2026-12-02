"""CatRisk Copilot: a live risk dashboard with an AI analyst on top of the BigQuery marts."""
import os
import re
from pathlib import Path

import pandas as pd
import streamlit as st
import yaml
from google import genai
from google.cloud import bigquery
from google.genai import errors, types

# --- Config: same pipeline.yaml as Terraform and the collectors (nothing hardcoded) ---
CONFIG_PATH = Path(__file__).resolve().parents[1] / "collect" / "config" / "pipeline.yaml"
CFG = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
PROJECT_ID = CFG["gcp"]["project_id"]
LOCATION = CFG["gcp"]["bq_location"]
MARTS = CFG["bigquery"]["datasets"]["marts"]
PROVIDER = CFG["assistant"]["provider"]
MODEL = CFG["assistant"]["model"]
FALLBACK_MODELS = CFG["assistant"].get("fallback_models", [])
LLM_LOCATION = CFG["assistant"]["location"]
PROVIDER_LABEL = "AI Studio" if PROVIDER == "ai_studio" else "Vertex AI"

MAX_ROWS = 200
MAX_BYTES_BILLED = 200 * 1024 * 1024  # BigQuery refuses any query reading more than 200 MB
MAX_TOOL_CALLS = 8
WRITE_KEYWORDS = re.compile(
    r"\b(insert|update|delete|merge|drop|create|alter|truncate|grant|revoke|call|execute|export|load)\b",
    re.IGNORECASE,
)

SYSTEM_PROMPT = f"""You are CatRisk Copilot, a data analyst for a Moroccan insurer.
You answer questions about natural-catastrophe exposure in Morocco (EVCAT regime, law 110-14)
using only the BigQuery dataset `{MARTS}`. Call get_marts_schema before writing SQL,
then run_sql. Never invent numbers: every figure must come from a query result.

Main objects in `{MARTS}`:
- q1_seismic_exposure_by_region: M>=4 earthquakes per region, M>=5 count, max magnitude.
- q2_drought_frequency_by_campaign: drought months per region and agricultural campaign (Sept->Aug).
- q3_source_coverage: share of earthquakes seen by USGS, EMSC or both, per magnitude class.
- q4_combined_cat_risk_ranking: seismic rank + drought rank per region.
- q5_usgs_revisions: USGS events revised after publication (SCD2). Can be empty: history grows daily.
- fct_seismic_event (1 row per earthquake), fct_climate_monthly (1 row per region x month),
  dim_region, dim_date, dim_magnitude_class.

Definitions and caveats to mention when relevant:
- Drought month = wet-season month (Oct->Apr) with < 50% of the region's normal rain (baseline 2010->today).
- An earthquake is attached to the nearest regional capital within 200 km. L'Oriental includes
  some northern Algerian events.
- These are exposure indicators, not insured losses.

Answer in English unless the user writes in another language. Be brief: a one-sentence answer
first, then 3 to 6 bullet points with figures, then "Source:" with the view or table used.
Use Markdown tables for rankings."""

SUGGESTIONS = [
    "Which regions face the most M5+ earthquakes?",
    "Where did drought hit hardest over the last 5 campaigns?",
    "How complementary are USGS and EMSC?",
    "Rank regions by combined seismic and drought risk.",
    "What was the strongest earthquake near Marrakech?",
    "How many M4+ earthquakes per year since 2015?",
]


# ------------------------------- Data access -------------------------------
@st.cache_resource
def get_bq_client() -> bigquery.Client:
    """BigQuery client using your Application Default Credentials."""
    return bigquery.Client(project=PROJECT_ID, location=LOCATION)


@st.cache_resource
def get_llm_client() -> genai.Client:
    """Gemini client.

    - ai_studio: free tier, API key read from the GEMINI_API_KEY environment variable.
    - vertex: same ADC as BigQuery, billed to the GCP project (needs a paid billing account).
    """
    if PROVIDER == "ai_studio":
        return genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return genai.Client(vertexai=True, project=PROJECT_ID, location=LLM_LOCATION)


def run_readonly(sql: str) -> pd.DataFrame:
    """Run a single read-only SELECT on the marts dataset, with a cost cap."""
    statement = sql.strip().rstrip(";").strip()
    if ";" in statement:
        raise ValueError("Only one statement is allowed.")
    if not re.match(r"^(select|with)\b", statement, re.IGNORECASE):
        raise ValueError("Only SELECT (or WITH ... SELECT) queries are allowed.")
    if WRITE_KEYWORDS.search(statement):
        raise ValueError("Write or admin keywords are not allowed.")

    job_config = bigquery.QueryJobConfig(
        default_dataset=f"{PROJECT_ID}.{MARTS}",
        maximum_bytes_billed=MAX_BYTES_BILLED,
    )
    rows = get_bq_client().query(statement, job_config=job_config).result(max_results=MAX_ROWS)
    return rows.to_dataframe()


@st.cache_data(ttl=600, show_spinner=False)
def load_kpis() -> dict:
    """Headline figures for the dashboard, refreshed every 10 minutes."""
    df = run_readonly("""
        SELECT
          (SELECT COUNT(*) FROM fct_seismic_event) AS n_quakes,
          (SELECT MAX(magnitude) FROM fct_seismic_event) AS max_mag,
          (SELECT r.region_name FROM fct_seismic_event f JOIN dim_region r USING (region_key)
           ORDER BY f.magnitude DESC LIMIT 1) AS max_region,
          (SELECT COUNT(*) FROM dim_region) AS n_regions,
          (SELECT ROUND(100 * COUNTIF(f.is_drought_month) / COUNT(*), 1)
           FROM fct_climate_monthly f JOIN dim_date d USING (date_key)
           WHERE d.is_wet_season
             AND d.campaign_start_year >= EXTRACT(YEAR FROM CURRENT_DATE()) - 6) AS drought_pct
    """)
    return df.iloc[0].to_dict()


@st.cache_data(ttl=600, show_spinner=False)
def load_view(name: str) -> pd.DataFrame:
    """Read one of the business views (whitelisted names only)."""
    allowed = {"q1_seismic_exposure_by_region", "q4_combined_cat_risk_ranking"}
    if name not in allowed:
        raise ValueError(f"Unknown view: {name}")
    return run_readonly(f"SELECT * FROM {name}")


# ------------------------------- LLM tools -------------------------------
def get_marts_schema() -> str:
    """List every table and view of the marts dataset with its columns and data types.

    Call this once before writing SQL, to use exact table and column names.
    """
    df = run_readonly(
        "SELECT table_name, column_name, data_type "
        "FROM INFORMATION_SCHEMA.COLUMNS ORDER BY table_name, ordinal_position"
    )
    return df.to_csv(index=False)


def run_sql(query: str) -> str:
    """Run one read-only BigQuery Standard SQL query on the marts dataset.

    Returns up to 200 rows as CSV, or an error message to fix the query.

    Args:
        query: A single SELECT (or WITH ... SELECT) statement. Tables can be
            referenced without dataset prefix, e.g. q4_combined_cat_risk_ranking.
    """
    try:
        df = run_readonly(query)
    except Exception as exc:  # returned to the model so it can correct its SQL
        return f"Error: {exc}"
    st.session_state.turn_results.append({"sql": query, "data": df})
    return df.to_csv(index=False) if not df.empty else "The query returned no rows."


def ask_copilot(history: list[dict]) -> str:
    """Let Gemini call the tools (automatic function calling), then return its answer."""
    contents = [
        types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part.from_text(text=m["content"])],
        )
        for m in history
    ]
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[get_marts_schema, run_sql],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(
            maximum_remote_calls=MAX_TOOL_CALLS
        ),
    )
    # Free-tier models are often overloaded (5xx): try the fallback models in order.
    last_error = None
    for model in [MODEL, *FALLBACK_MODELS]:
        try:
            response = get_llm_client().models.generate_content(
                model=model, contents=contents, config=config
            )
        except (errors.ServerError, errors.ClientError) as exc:
            # 5xx = overloaded, 404 = model name unknown for this key: try the next model.
            if isinstance(exc, errors.ClientError) and exc.code != 404:
                raise
            last_error = exc
            st.session_state.turn_results = []  # drop evidence from the failed attempt
            continue
        text = (response.text or "").strip() or "I couldn't produce an answer. Try rephrasing."
        return text if model == MODEL else f"{text}\n\n*Answered by fallback model `{model}`.*"
    raise last_error


# ---------------------------------- UI ----------------------------------
st.set_page_config(page_title="CatRisk Copilot", page_icon="🌸", layout="wide")
st.markdown(
    """
    <style>
      .hero {background: linear-gradient(135deg, #fce4ec 0%, #f8bbd0 45%, #e1bee7 100%);
             border-radius: 22px; padding: 28px 32px; margin-bottom: 18px;
             box-shadow: 0 8px 24px rgba(236, 64, 122, 0.12);}
      .hero h1 {margin: 0; color: #4a148c; font-size: 2.3rem;}
      .hero p {margin: 6px 0 0; color: #6a1b9a; font-size: 1.05rem;}
      .live {display: inline-block; margin-top: 14px; padding: 4px 14px; border-radius: 999px;
             background: rgba(255,255,255,0.75); color: #ad1457; font-size: 0.8rem; font-weight: 600;}
      .live::before {content: "● "; color: #43a047;}
      div[data-testid="stMetric"] {background: #fff5f9; border: 1px solid #f8bbd0;
             border-radius: 16px; padding: 14px 18px;}
      div[data-testid="stMetric"] * {color: #4a148c;}
      div[data-testid="stMetricLabel"] p {color: #ad1457; font-weight: 600;}
      div[data-testid="stMetricDelta"] {background: #f8bbd0 !important; border-radius: 999px;}
      div[data-testid="stMetricDelta"] * {color: #4a148c !important;}
      div[data-testid="stMetricDelta"] svg {display: none;}
    </style>
    """,
    unsafe_allow_html=True,
)
st.markdown(
    f"""
    <div class="hero">
      <h1>🌸 CatRisk Copilot</h1>
      <span class="live">Live · {PROJECT_ID}.{MARTS} · {MODEL} on {PROVIDER_LABEL}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

# Headline KPIs
try:
    with st.spinner("Loading live figures from BigQuery…"):
        kpi = load_kpis()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("🌋 Earthquakes tracked", f"{int(kpi['n_quakes']):,}")
    c2.metric("⚠️ Strongest event", f"M{kpi['max_mag']:.1f}", kpi["max_region"], delta_color="off")
    c3.metric("📍 Regions covered", int(kpi["n_regions"]))
    c4.metric(
        "🏜️ Dry wet-season months", f"{kpi['drought_pct']} %", "last 5 campaigns",
        delta_color="off",
    )
except Exception as exc:
    st.warning(f"Could not load the KPIs from BigQuery: {exc}")

with st.sidebar:
    st.markdown("### 🌸 About")
    st.caption(
        "CatRisk Copilot turns public USGS, EMSC and Open-Meteo data into risk indicators "
        "for the EVCAT regime. The AI only reads the `marts` dataset: one SELECT at a time, "
        "200 rows max, 200 MB scan cap."
    )
    st.divider()
    if st.button("🧹 Clear conversation", use_container_width=True):
        st.session_state.messages = []
    st.caption("Exposure indicators, not insured losses.")

if "messages" not in st.session_state:
    st.session_state.messages = []

tab_ask, tab_glance = st.tabs(["💬 Ask CatRisk", "🗺️ Risk at a glance"])


def show_evidence(results: list[dict]) -> None:
    """The SQL and data behind an answer."""
    if not results:
        return
    label = "query" if len(results) == 1 else "queries"
    with st.expander(f"🔎 Behind the answer · {len(results)} {label}"):
        for result in results:
            st.code(result["sql"], language="sql")
            st.dataframe(result["data"], use_container_width=True, hide_index=True)


with tab_ask:
    st.markdown("**✨ Try one of these**")
    chip_cols = st.columns(3)
    for i, suggestion in enumerate(SUGGESTIONS):
        if chip_cols[i % 3].button(suggestion, key=f"chip_{i}", use_container_width=True):
            st.session_state.pending = suggestion

    for message in st.session_state.messages:
        with st.chat_message(message["role"], avatar="🙋‍♀️" if message["role"] == "user" else "🌸"):
            st.markdown(message["content"])
            show_evidence(message.get("results", []))

    question = st.chat_input("Ask about seismic or drought risk…") or st.session_state.pop(
        "pending", None
    )
    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user", avatar="🙋‍♀️"):
            st.markdown(question)

        with st.chat_message("assistant", avatar="🌸"):
            st.session_state.turn_results = []
            try:
                with st.spinner("Querying BigQuery…"):
                    answer = ask_copilot(st.session_state.messages)
            except KeyError:
                answer = "🔑 Set the GEMINI_API_KEY environment variable, then restart the app."
            except errors.ClientError as exc:
                answer = f"⚠️ {PROVIDER_LABEL} rejected the request ({exc.code}): {exc.message}"
            except errors.ServerError as exc:
                answer = (
                    f"⏳ {PROVIDER_LABEL} is overloaded right now ({exc.code}: {exc.message}). "
                    "Please try again in a minute."
                )
            st.markdown(answer)
            results = st.session_state.turn_results
            show_evidence(results)

        st.session_state.messages.append(
            {"role": "assistant", "content": answer, "results": results}
        )

with tab_glance:
    try:
        ranking = load_view("q4_combined_cat_risk_ranking")
        exposure = load_view("q1_seismic_exposure_by_region")
    except Exception as exc:
        st.warning(f"Could not load the business views: {exc}")
    else:
        left, right = st.columns([3, 2])
        with left:
            st.markdown("#### 🏆 Combined risk ranking")
            st.dataframe(
                ranking,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "region_name": "Region",
                    "m4_events_per_year": st.column_config.ProgressColumn(
                        "M4+ quakes / year", format="%.2f", min_value=0,
                        max_value=float(ranking["m4_events_per_year"].max() or 1),
                    ),
                    "drought_month_share": st.column_config.ProgressColumn(
                        "Drought month share", format="%.2f", min_value=0, max_value=1,
                    ),
                    "seismic_rank": "Seismic rank",
                    "drought_rank": "Drought rank",
                },
            )
        with right:
            st.markdown("#### 🌋 M4+ earthquakes by region")
            st.bar_chart(
                exposure.set_index("region_name")["n_events_m4_plus"],
                color="#ec407a",
                horizontal=True,
            )
        st.caption(
            "Source: marts.q4_combined_cat_risk_ranking and marts.q1_seismic_exposure_by_region. "
            "Region = nearest regional capital within 200 km (approximation)."
        )
