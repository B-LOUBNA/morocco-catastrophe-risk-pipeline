<div align="center">

# 🌸 Morocco Catastrophe Risk Pipeline 🌸

### *Earthquake & drought risk indicators for the Moroccan insurance market*

<br/>

![GCP](https://img.shields.io/badge/Google_Cloud-europe--west9-f48fb1?style=for-the-badge&logo=googlecloud&logoColor=white)
![Terraform](https://img.shields.io/badge/Terraform-IaC-ce93d8?style=for-the-badge&logo=terraform&logoColor=white)
![Cloud Run](https://img.shields.io/badge/Cloud_Run-ingestion-f8bbd0?style=for-the-badge&logo=googlecloud&logoColor=white)
<br/>
![BigQuery](https://img.shields.io/badge/BigQuery-warehouse-f06292?style=for-the-badge&logo=googlebigquery&logoColor=white)
![dbt](https://img.shields.io/badge/dbt-1.9-ec407a?style=for-the-badge&logo=dbt&logoColor=white)
![Airflow](https://img.shields.io/badge/Cloud_Composer-Airflow_2-ba68c8?style=for-the-badge&logo=apacheairflow&logoColor=white)
<br/>
![Python](https://img.shields.io/badge/Python-3.11-f48fb1?style=flat-square&logo=python&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-21_passed-f8bbd0?style=flat-square&logo=pytest&logoColor=white)
![dbt tests](https://img.shields.io/badge/dbt_build-all_PASS-ec407a?style=flat-square)
![ruff](https://img.shields.io/badge/lint-ruff-ce93d8?style=flat-square)
![CI](https://github.com/B-LOUBNA/morocco-catastrophe-risk-pipeline/actions/workflows/ci.yml/badge.svg)

<br/>

**🏠 EVCAT (law 110-14) · 🌍 Seismic exposure · 🌾 Drought · 📍 12 regions**

<br/>

<img src="docs/screenshots/dag_green_run.png" alt="Green DAG run" width="90%"/>

<sub>✨ <i>End-to-end run on Cloud Composer: 3 collectors in parallel, then dbt freshness → snapshot → build.</i></sub>

</div>

<br/>

---

## 🎀 Table of contents

| | | |
|---|---|---|
| 💡 [Context](#-context) | 🏗️ [Architecture](#%EF%B8%8F-architecture) | 🧁 [Data model](#-data-model) |
| 💬 [Business questions](#-business-questions) | ✨ [Design choices](#-design-choices) | 📸 [Gallery](#-gallery) |
| 🚀 [Deploy & run](#-deploy--run) | 🔐 [Security & cost](#-security--cost) | 🌷 [Limitations](#-limitations) |

---

## 💡 Context

Since 2019, insurers cover natural catastrophes under **EVCAT** (law 110-14). The **FSEC** fund covers the uninsured.
After **Al Haouz** (Sept. 2023, M6.8) and several years of drought, two questions matter:

> 🌍 Where is the seismic exposure?
> 🌾 How often would a drought cover trigger?

### 🌐 Sources

| | Source | Data | Why |
|---|---|---|---|
| 🌋 | [**USGS** FDSN API](https://earthquake.usgs.gov/fdsnws/event/1/) | Earthquakes | Stable. Events get **revised** (status, magnitude), which makes SCD2 meaningful. `updatedafter` for incremental. |
| 🇪🇺 | [**EMSC** SeismicPortal](https://www.seismicportal.eu/fdsnws/event/1/) | Earthquakes | Better Maghreb coverage: **3.4×** more events than USGS. |
| ☁️ | [**Open-Meteo** Archive](https://open-meteo.com/en/docs/historical-weather-api) | Daily rain, temp, ET0 | Drought signal: water balance = rain − ET0. |

<sub>✨ Public APIs only, no scraping. All three change over time.</sub>

---

## 🏗️ Architecture

```mermaid
%%{init: {'theme':'base', 'themeVariables': {
  'primaryColor':'#fce4ec', 'primaryTextColor':'#4a148c', 'primaryBorderColor':'#f06292',
  'lineColor':'#ec407a', 'secondaryColor':'#f3e5f5', 'tertiaryColor':'#fff0f6',
  'clusterBkg':'#fff5f9', 'clusterBorder':'#f8bbd0', 'fontFamily':'Trebuchet MS'}}}%%
flowchart LR
  subgraph TF ["🌸 Infra as code · terraform apply · GCP europe-west9"]
    subgraph collect ["PART 1 · COLLECT"]
      S1["🌋 USGS API"] --> CR
      S2["🇪🇺 EMSC API"] --> CR
      S3["☁️ Open-Meteo API"] --> CR
      CR["Cloud Run · mcr-collector<br/>private · SA mcr-collector"] -->|"1 NDJSON file per run"| G[("GCS landing bucket<br/>dataset/source=x/dt=YYYY-MM-DD/")]
      G -->|"load job · WRITE_TRUNCATE<br/>on the day partition"| L[("BigQuery raw<br/>usgs · emsc · open_meteo")]
    end
    subgraph transform ["PART 2 · TRANSFORM"]
      O["Cloud Composer 3<br/>DAG mcr_catastrophe_risk_pipeline"] -->|"1 · trigger collect (ID token)"| CR
      O -->|"2 · dbt freshness → snapshot → build"| D["dbt · isolated venv"]
      L --> D
      D --> C[("curated<br/>stg_* + USGS/EMSC reconciliation")]
      D --> SN[("snapshots<br/>snap_usgs_events · SCD2")]
      D --> M[("marts<br/>dim_* · fct_* · views q1..q5")]
    end
  end
  GH["GitHub"] -->|"gcloud builds submit"| CB["Cloud Build · SA mcr-build"] --> AR[("Artifact Registry<br/>image tag = git SHA")] --> CR
```

---

## 🧁 Data model

### 🥚 Raw

- USGS and EMSC: GeoJSON feature stored as-is in a `JSON` column (schema-on-read).
- Open-Meteo: typed columns. The collector pivots the API's columnar answer.
- One row per record **per run**. Partitioned by `ingested_at`.

### 🧹 Curated

- Latest version per key (`row_number()`), typed columns, range guards.
- `int_seismic_events_reconciled`: USGS and EMSC events are the same quake if **≤ 60 s and ≤ 50 km** apart.

<div align="center">

| ✨ Coverage | Earthquakes |
|:---|---:|
| 🇪🇺 EMSC only | 5,200 |
| ✨ **Both** | **1,531** · *77 % of USGS confirmed by EMSC* |
| 🌋 USGS only | 465 |
| **Total** | **7,196** *(from 8,727 raw events)* |

</div>

### ⭐ Star schema (`marts`)

```mermaid
%%{init: {'theme':'base', 'themeVariables': {'primaryColor':'#fce4ec','primaryBorderColor':'#f06292','lineColor':'#ec407a','primaryTextColor':'#4a148c'}}}%%
erDiagram
  FCT_SEISMIC_EVENT }o--|| DIM_DATE : "date_key"
  FCT_SEISMIC_EVENT }o--|| DIM_REGION : "region_key"
  FCT_SEISMIC_EVENT }o--|| DIM_MAGNITUDE_CLASS : "magnitude_class"
  FCT_CLIMATE_MONTHLY }o--|| DIM_DATE : "date_key (month start)"
  FCT_CLIMATE_MONTHLY }o--|| DIM_REGION : "region_key"
```

| Table | 🎯 Grain |
|---|---|
| `fct_seismic_event` | 1 earthquake within 200 km of a regional capital |
| `fct_climate_monthly` | 1 region × 1 month (rain, ET0, water balance, drought flag) |
| `dim_region` | 1 region (seed, 12 rows) |
| `dim_date` | 1 day, with agricultural campaign (Sept → Aug) and wet season |
| `dim_magnitude_class` | 1 class: minor → major |

### 🕰️ SCD2

`snap_usgs_events`, `timestamp` strategy on USGS `updated`.
Al Haouz (`us7000kufc`) was still revised by USGS in **Feb. 2026**.

### 📊 Volumes after the first full run

<div align="center">

| Layer | Table | Rows |
|:---|:---|---:|
| 🥚 raw | `usgs_events` · `emsc_events` · `open_meteo_daily` | 5,995 · 6,750 · 74,544 |
| 🧹 curated | `stg_usgs_events` · `stg_emsc_events` · `stg_open_meteo_daily` | 1,996 · 6,731 · 74,160 |
| 🧹 curated | `int_seismic_events_reconciled` | 7,196 |
| 🕰️ snapshots | `snap_usgs_events` | 1,996 |
| ⭐ marts | `fct_seismic_event` · `fct_climate_monthly` | 5,990 · 2,448 |
| ⭐ marts | `dim_date` · `dim_region` · `dim_magnitude_class` | 10,198 · 12 · 5 |

<sub>Raw > curated on purpose: every run is kept, dbt keeps the latest version.</sub>

</div>

---

## 💬 Business questions

Five dbt views in `marts`. Each SQL file starts with its question.

| | View | Question |
|---|---|---|
| 1️⃣ | `q1_seismic_exposure_by_region` | Which regions are most exposed to M ≥ 4 quakes? |
| 2️⃣ | `q2_drought_frequency_by_campaign` | How many drought months per region and campaign? |
| 3️⃣ | `q3_source_coverage` | How complementary are USGS and EMSC? |
| 4️⃣ | `q4_combined_cat_risk_ranking` | Which regions combine seismic **and** drought risk? |
| 5️⃣ | `q5_usgs_revisions` | How often does USGS revise an event? |

> 🌾 **Drought month** = wet-season month (Oct → Apr) with < 50 % of the region's normal rain. A simple parametric trigger.

**🔎 Findings**
- ⚠️ **Marrakech-Safi**: M6.8 (Al Haouz 2023). **Tanger-Tétouan-Al Hoceïma**: M6.3 (Al Hoceïma 2004).
- 🏜️ **Dakhla-Oued Ed-Dahab** is #1 for drought (38 % dry months). **Souss-Massa** and **Laâyoune** combine both risks.

### 🌸 CatRisk Copilot (Streamlit)

A small app on top of the marts (`app/streamlit_app.py`).

- **Live KPIs** and a **Risk at a glance** tab (ranking + chart), read from the views.
- **AI chat**: Gemini writes the SQL through two tools (`get_marts_schema`, `run_sql`). The SQL and data behind each answer are shown.
- Guardrails: one `SELECT` at a time, `marts` only, 200 rows, 200 MB scan cap.
- Model and provider live in `pipeline.yaml`, with fallback models. It runs on the Gemini free tier, so the chat can be busy (503) at peak hours.

```bash
pip install -r app/requirements.txt
export GEMINI_API_KEY=<your AI Studio key>
streamlit run app/streamlit_app.py
```

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/copilot_home.png" alt="CatRisk Copilot home"/><br/>
      <sub>🌸 <b>Home</b>: live KPIs from the marts</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/copilot_chat.png" alt="CatRisk Copilot answer"/><br/>
      <sub>💬 <b>AI answer</b>: SQL written by Gemini, figures from BigQuery</sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="docs/screenshots/copilot_glance.png" alt="Risk at a glance" width="80%"/><br/>
      <sub>🗺️ <b>Risk at a glance</b>: combined ranking (q4) and M4+ quakes by region (q1)</sub>
    </td>
  </tr>
</table>

---

## ✨ Design choices

<details open>
<summary><b>🎛️ One config file</b></summary>

`collect/config/pipeline.yaml` is read by Terraform (`yamldecode`) and by Python.
New raw table = YAML change only (`for_each`).
</details>

<details open>
<summary><b>🔁 Idempotent & incremental</b></summary>

- USGS / EMSC: `updatedafter`. Open-Meteo: reload the last 10 days (no revision timestamp).
- One immutable file per run. The load job rewrites the **day partition** (`table$YYYYMMDD`, `WRITE_TRUNCATE`) from all files of that day.
- Re-running never duplicates.
</details>

<details open>
<summary><b>🛡️ Robustness</b></summary>

Backoff on 429/5xx · FDSN `204` handled · guard on API result caps · resumable GCS upload.
</details>

<details open>
<summary><b>🔐 Least privilege</b></summary>

3 service accounts (build, collector, composer).
Roles on the bucket / dataset / service, not on the project.
Cloud Run is private: anonymous call = `403`.
</details>

<details open>
<summary><b>🧪 Tests</b></summary>

- 21 pytest unit tests, no network (`monkeypatch`). Ruff lint.
- dbt: `unique` / `not_null` on keys, `relationships`, `accepted_values`, 2 singular tests, `source freshness`.
- GitHub Actions on every push: ruff, pytest, `terraform fmt` + `validate`. No GCP access needed.
</details>

<details open>
<summary><b>📦 dbt in its own venv</b></summary>

Created inside each Airflow task. No dependency conflict with Airflow, about 1 min of install.
</details>

---

## 📸 Gallery

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/dag_home.png" alt="Airflow home"/><br/>
      <sub>🌀 <b>Airflow</b>: <code>@daily</code>, no failed run</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/google_storage.png" alt="GCS landing bucket"/><br/>
      <sub>🪣 <b>Landing bucket</b>: one NDJSON file per run</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/bigquery_datasets.png" alt="BigQuery datasets"/><br/>
      <sub>🗄️ <b>BigQuery</b>: raw → curated → snapshots → marts</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/details_per_table.png" alt="Rows per table"/><br/>
      <sub>📊 <b>Rows per table</b> (<code>__TABLES__</code>)</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/datasets_resume.png" alt="Dataset summary"/><br/>
      <sub>✨ <b>Summary per layer</b></sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/ci_github_actions.png" alt="GitHub Actions CI"/><br/>
      <sub>✅ <b>CI</b>: ruff · pytest · terraform fmt/validate on every push</sub>
    </td>
  </tr>
</table>

---

## 🚀 Deploy & run

Needs: a GCP project with billing, `gcloud`, Terraform ≥ 1.5, Python 3.11.

```bash
# 1 · Set gcp.project_id in collect/config/pipeline.yaml
gcloud auth login && gcloud auth application-default login

# 2 · Python env + tests
python -m venv .venv && .venv/Scripts/activate      # Windows
pip install -r requirements-dev.txt && pytest

# 3 · Base infra (the image must exist before Cloud Run)
cd terraform && terraform init
terraform apply -target=google_project_service.apis \
  -target=google_artifact_registry_repository.ingestion \
  -target=google_service_account.build -target=google_project_iam_member.build

# 4 · Build the image (tag = git SHA)
cd .. && TAG=$(git rev-parse --short HEAD)
gcloud builds submit collect --config=collect/cloudbuild.yaml --region=europe-west9 \
  --service-account=projects/<PROJECT>/serviceAccounts/mcr-build@<PROJECT>.iam.gserviceaccount.com \
  --substitutions=_REGION=europe-west9,_REPO=mcr-ingestion,_TAG=$TAG

# 5 · Everything else (Cloud Run, BigQuery, Composer, DAG + dbt upload)
cp terraform/terraform.tfvars.example terraform/terraform.tfvars   # set ingestion_image_tag
cd terraform && terraform apply

# 6 · One-off backfill, run locally (too long for the 10-min Cloud Run timeout)
cd .. && PYTHONPATH=collect/src python -c "import usgs, emsc, open_meteo; [m.run() for m in (usgs, emsc, open_meteo)]"

# 7 · Airflow UI → mcr_catastrophe_risk_pipeline → ▶ Trigger DAG
```

> 💡 PowerShell: quote args with `=` and a dot, e.g. `terraform destroy "-target=google_composer_environment.airflow"`.

### 🧁 Run dbt locally

```bash
# Short path on purpose: Windows long-path limit with dbt dependencies
python -m venv C:/dbtvenv && C:/dbtvenv/Scripts/pip install -r transformation/dbt/requirements.txt
cd transformation/dbt
export GCP_PROJECT_ID=<PROJECT> BQ_LOCATION=europe-west9
dbt source freshness --profiles-dir . && dbt snapshot --profiles-dir . && dbt build --profiles-dir .
```

### ✋ Not in Terraform (and why)

| Step | Why |
|---|---|
| Project creation + billing link | Terraform needs an existing project (bootstrap) |
| Budget alert (10 $) | Needs billing-account permissions, set once in the console |
| Image build (`gcloud builds submit`) | The image must exist before Cloud Run. Next step: build + deploy in CI |

---

## 🔐 Security & cost

- 🔑 No secrets. ADC locally, service accounts in GCP. `.env`, `*.tfvars`, `*.tfstate` are git-ignored.
- 💸 Everything scales to zero **except Composer** (billed while idle). I destroy it after each demo: `terraform destroy "-target=google_composer_environment.airflow"`.
- 🔔 Budget alert at 10 $.

---

## 🌷 Limitations

- 📍 Quakes are attached to the **nearest regional capital (≤ 200 km)**. L'Oriental gets some Algerian events. Next step: point-in-polygon.
- 🌦️ One weather point per region (its capital). Agadir is not the whole Souss-Massa.
- 📅 Drought baseline starts in 2010 (free API quota). Short for a climate normal.
- 🧾 No policy or claims data: rankings are exposure proxies, not losses.
- 🕰️ SCD2 history starts at the first snapshot. `q5` fills up with daily runs.
- 🤖 CI runs lint, unit tests and Terraform validation. Image build + deploy are still manual (next step: CD).

---

## 🗂️ Repository layout

```
🌸 morocco-catastrophe-risk-pipeline
├── collect/                  PART 1 · ingestion (Cloud Run)
│   ├── config/pipeline.yaml    shared config (Terraform + Python)
│   ├── src/                    usgs · emsc · open_meteo · storage · loader · main
│   ├── tests/                  21 unit tests
│   └── Dockerfile · cloudbuild.yaml
├── transformation/           PART 2
│   ├── dags/                   Airflow DAG
│   └── dbt/                    curated · marts · business · snapshots · tests · seeds
├── terraform/                apis · collect · transformation · variables · outputs
├── .github/workflows/ci.yml  ruff · pytest · terraform fmt/validate
└── docs/screenshots/
```

<br/>

<div align="center">

---

✨ *Capstone project · Data Engineering bootcamp* ✨

<sub>🌸 Loubna Badaoui · 2026 🌸</sub>

</div>
