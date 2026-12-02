<div align="center">

# 🌸 Morocco Catastrophe Risk Pipeline 🌸

### *Turning public earthquake & weather data into natural-catastrophe risk indicators for the Moroccan insurance market*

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
![dbt tests](https://img.shields.io/badge/dbt_build-43%2F43_PASS-ec407a?style=flat-square)
![ruff](https://img.shields.io/badge/lint-ruff-ce93d8?style=flat-square)

<br/>

**🏠 EVCAT regime (law 110-14) · 🌍 Seismic exposure · 🌾 Agricultural drought · 📍 12 Moroccan regions**

<br/>

<img src="docs/screenshots/dag_green_run.png" alt="Green DAG run" width="90%"/>

<sub>✨ <i>The whole pipeline running end-to-end on Cloud Composer: 3 collectors in parallel, then dbt freshness → snapshot → build.</i></sub>

</div>

<br/>

---

## 🎀 Table of contents

| | | |
|---|---|---|
| 💡 [Why this project](#-why-this-project) | 🏗️ [Architecture](#%EF%B8%8F-architecture) | 🧁 [Data model](#-data-model) |
| 💬 [Business questions](#-business-questions) | ✨ [Engineering choices](#-engineering-choices) | 📸 [Gallery](#-gallery) |
| 🚀 [Deploy & run](#-deploy--run) | 🔐 [Security & cost](#-security--cost) | 🌷 [Honest limitations](#-honest-limitations) |

---

## 💡 Why this project

Since 2019, Moroccan insurers cover catastrophic events under the **EVCAT** regime (law 110-14),
and the **FSEC** fund covers the uninsured. The **Al Haouz earthquake** (September 2023, M6.8) and
the recent **droughts** made two questions very concrete for an insurer:

> 🌍 *Where is the seismic exposure?*
> 🌾 *How often would a drought cover be triggered?*

### 🌐 Data sources

| | Source | What | Why it's a great fit |
|---|---|---|---|
| 🌋 | [**USGS** FDSN Event API](https://earthquake.usgs.gov/fdsnws/event/1/) | Earthquakes (GeoJSON) | Free & stable, and it **revises events** (`automatic` → `reviewed`, magnitude corrections): a real **SCD2** use case. Native incremental with `updatedafter`. |
| 🇪🇺 | [**EMSC** SeismicPortal](https://www.seismicportal.eu/fdsnws/event/1/) | Earthquakes (GeoJSON) | Much better coverage of the Maghreb: **3.4×** more events than USGS in the area |
| ☁️ | [**Open-Meteo** Archive API](https://open-meteo.com/en/docs/historical-weather-api) | Daily rain, max temperature, evapotranspiration | Drought signal per region: **water balance = rain − ET0** |

<sub>✨ All sources are public APIs: legal and polite to collect (no scraping), and they change over time.</sub>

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

### 🥚 Raw: what the APIs said, untouched

`raw.usgs_events` and `raw.emsc_events` keep the GeoJSON feature as-is in a `JSON` column (**schema-on-read**),
while `raw.open_meteo_daily` has typed columns (the collector pivots Open-Meteo's columnar answer).
They hold one row per record per run, partitioned by `ingested_at`.

### 🧹 Curated: clean, typed, deduplicated

- The **latest version** per key (`row_number()` dedup), typed columns, and **range guards** (magnitude 0–10, rain ≥ 0, temperature −30…60 °C).
- `int_seismic_events_reconciled` merges USGS and EMSC: two events are the **same physical earthquake** when they are **≤ 60 s and ≤ 50 km** apart.

<div align="center">

| ✨ Source coverage | Earthquakes |
|:---|---:|
| 🇪🇺 EMSC only | 5,200 |
| ✨ **Both sources** | **1,531** · *77 % of USGS events confirmed by EMSC* |
| 🌋 USGS only | 465 |
| ✨ **Total** | **7,196 physical earthquakes** *(from 8,727 raw events)* |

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

| Table | 🎯 Grain | Notes |
|---|---|---|
| `fct_seismic_event` | one physical earthquake within 200 km of a regional capital | magnitude, depth, source coverage, distance to capital |
| `fct_climate_monthly` | one region × one month | rain, ET0, water balance, ratio to normal, `is_drought_month` |
| `dim_region` | 12 Moroccan regions (dbt seed) | represented by their regional capital |
| `dim_date` | one day | calendar + **agricultural campaign (Sept → Aug)** + wet season |
| `dim_magnitude_class` | one severity class | minor · light · moderate · strong · major |

### 🕰️ SCD2 history

`snapshots.snap_usgs_events` uses the `timestamp` strategy on the USGS `updated` field.
💡 *Example: the Al Haouz event `us7000kufc` was still being revised by USGS in **February 2026**, 2.5 years after the quake.*

### 📊 Volumes (BigQuery, after the first full run)

<div align="center">

| Dataset | Table | Rows |
|:---|:---|---:|
| 🥚 raw | `usgs_events` | 5,995 |
| 🥚 raw | `emsc_events` | 6,750 |
| 🥚 raw | `open_meteo_daily` | 74,544 |
| 🧹 curated | `stg_usgs_events` | 1,996 |
| 🧹 curated | `stg_emsc_events` | 6,731 |
| 🧹 curated | `stg_open_meteo_daily` | 74,160 |
| 🧹 curated | `int_seismic_events_reconciled` | 7,196 |
| 🕰️ snapshots | `snap_usgs_events` | 1,996 |
| ⭐ marts | `fct_seismic_event` | 5,990 |
| ⭐ marts | `fct_climate_monthly` | 2,448 |
| ⭐ marts | `dim_date` · `dim_region` · `dim_magnitude_class` | 10,198 · 12 · 5 |

<sub>Raw holds more rows than curated on purpose: every run is kept, and dbt keeps the latest version.</sub>

</div>

---

## 💬 Business questions

All five are dbt **views** in `marts`, with the question written at the top of each SQL file.

| | View | Question |
|---|---|---|
| 1️⃣ | `q1_seismic_exposure_by_region` | Which regions are the most exposed to potentially damaging earthquakes (M ≥ 4)? |
| 2️⃣ | `q2_drought_frequency_by_campaign` | How many drought months per region and agricultural campaign? Is it getting worse? |
| 3️⃣ | `q3_source_coverage` | How complementary are USGS and EMSC, per magnitude class? |
| 4️⃣ | `q4_combined_cat_risk_ranking` | Which regions combine seismic **and** drought exposure (priority for EVCAT and crop cover reviews)? |
| 5️⃣ | `q5_usgs_revisions` | How often does USGS revise an event after publication (SCD2 history)? |

> 🌾 **Drought month** = a wet-season month (Oct → Apr) with **less than 50 %** of the region's normal rainfall for that calendar month: a simple, parametric-insurance-style trigger.

**🔎 A few findings**
- ⚠️ **Marrakech-Safi** holds the strongest event (M6.8, Al Haouz 2023), and **Tanger-Tétouan-Al Hoceïma** has the M6.3 Al Hoceïma 2004 quake.
- 🏜️ **Dakhla-Oued Ed-Dahab** ranks #1 for drought (38 % of wet-season months are dry), while **Souss-Massa** and **Laâyoune** combine both risks.

---

## ✨ Engineering choices

<details open>
<summary><b>🎛️ One config file for infra and code</b></summary>

`collect/config/pipeline.yaml` is read by **Terraform** (`yamldecode`) and by the **Python** code.
Adding a raw table only means editing the YAML: Terraform creates it with `for_each`, and no `.tf` change is needed.
</details>

<details open>
<summary><b>🔁 Idempotent & incremental collect</b></summary>

- USGS and EMSC use `updatedafter`. Open-Meteo has no revision timestamp, so it reloads the last 10 days.
- Every run lands **one immutable file**. The load job then replaces the **day partition** (`table$YYYYMMDD`, `WRITE_TRUNCATE`) from all files of that day, so re-runs **never duplicate rows**.
</details>

<details open>
<summary><b>🛡️ Robustness</b></summary>

- Retry with backoff on HTTP 429/5xx (Open-Meteo)
- FDSN `204 No Content` handled (EMSC)
- A guard against API result caps (USGS 20,000)
- A resumable, chunked GCS upload for big files
</details>

<details open>
<summary><b>🔐 Least privilege</b></summary>

- Three dedicated service accounts: **build**, **collector** and **composer**.
- Roles are granted on the **bucket / dataset / service itself** rather than project-wide.
- The Cloud Run service is private: an anonymous call gets `403`.
</details>

<details open>
<summary><b>🧪 Tests everywhere</b></summary>

- **21 pytest** unit tests with no network calls (`monkeypatch`), plus **ruff** lint
- **dbt**: `unique` / `not_null` on every key, `relationships` from facts to dims, `accepted_values`, **2 singular tests**, and `source freshness` → **43/43 PASS**
</details>

<details open>
<summary><b>📦 dbt in its own virtualenv inside Airflow</b></summary>

This avoids any dependency conflict with Airflow, at the cost of about 1 min of `pip install` per task.
</details>

---

## 📸 Gallery

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/dag_home.png" alt="Airflow home"/><br/>
      <sub>🌀 <b>Airflow</b>: the DAG scheduled <code>@daily</code>, with no failed runs</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/google_storage.png" alt="GCS landing bucket"/><br/>
      <sub>🪣 <b>Landing bucket</b>: one NDJSON file per run, with Hive-style partitions</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/bigquery_datasets.png" alt="BigQuery datasets"/><br/>
      <sub>🗄️ <b>BigQuery</b>: the raw → curated → snapshots → marts layers</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/details_per_table.png" alt="Rows per table"/><br/>
      <sub>📊 <b>Rows per table</b>, read from <code>__TABLES__</code> metadata (free query)</sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="docs/screenshots/datasets_resume.png" alt="Dataset summary" width="70%"/><br/>
      <sub>✨ <b>Dataset summary</b>: tables, rows and size per layer</sub>
    </td>
  </tr>
</table>

---

## 🚀 Deploy & run

**Prerequisites:** a GCP project with billing, `gcloud`, Terraform ≥ 1.5 and Python 3.11.

```bash
# 1 · Configure: set gcp.project_id (and region if needed) in collect/config/pipeline.yaml
gcloud auth login && gcloud auth application-default login

# 2 · Python env + tests
python -m venv .venv && .venv/Scripts/activate      # Windows
pip install -r requirements-dev.txt && pytest

# 3 · Infra without the service (the image must exist first)
cd terraform && terraform init
terraform apply -target=google_project_service.apis \
  -target=google_artifact_registry_repository.ingestion \
  -target=google_service_account.build -target=google_project_iam_member.build

# 4 · Build the ingestion image (tag = git SHA)
cd .. && TAG=$(git rev-parse --short HEAD)
gcloud builds submit collect --config=collect/cloudbuild.yaml --region=europe-west9 \
  --service-account=projects/<PROJECT>/serviceAccounts/mcr-build@<PROJECT>.iam.gserviceaccount.com \
  --substitutions=_REGION=europe-west9,_REPO=mcr-ingestion,_TAG=$TAG

# 5 · Everything else (Cloud Run, BigQuery, Composer, DAG + dbt upload)
cp terraform/terraform.tfvars.example terraform/terraform.tfvars   # set ingestion_image_tag
cd terraform && terraform apply

# 6 · One-off backfill from your machine (the Open-Meteo backfill exceeds the 10-min Cloud Run timeout)
cd .. && PYTHONPATH=collect/src python -c "import usgs, emsc, open_meteo; [m.run() for m in (usgs, emsc, open_meteo)]"

# 7 · Airflow UI → mcr_catastrophe_risk_pipeline → ▶ Trigger DAG (then it runs daily)
```

> 💡 **Windows / PowerShell:** quote arguments that contain `=` and a dot, e.g. `terraform destroy "-target=google_composer_environment.airflow"`.

---

## 🔐 Security & cost

- 🔑 **No secret anywhere**: auth uses Application Default Credentials locally and service accounts in GCP. `.env`, `*.tfvars` and `*.tfstate` are git-ignored (`terraform.tfvars.example` is committed).
- 💸 Everything **scales to zero except Cloud Composer, which is billed while idle**. After the demo, run:
  `terraform destroy "-target=google_composer_environment.airflow"`. A later `terraform apply` recreates it identically.
- 🔔 A **10 $ budget alert** watches the project.

---

## 🌷 Honest limitations

- 📍 **Region assignment is approximate**: an earthquake is attached to the **nearest regional capital within 200 km**, which inflates *L'Oriental* with northern Algerian seismicity. *Next step: point-in-polygon with official region boundaries.*
- 🌦️ **One weather point per region** (its capital) does not represent the whole region (e.g. coastal Agadir for Souss-Massa).
- 📅 **Drought baseline = 2010 → today** (free API quota), which is short for a 30-year climate normal.
- 🧾 **No insurance data** (policies, claims): rankings are **exposure proxies**, not losses.
- 🕰️ **SCD2 history starts at the first snapshot**: `q5_usgs_revisions` fills up over the daily runs.
- 🤖 The image tag is passed to Terraform by hand; a CI/CD pipeline (Cloud Build trigger or GitHub Actions) would automate build + deploy.

---

## 🗂️ Repository layout

```
🌸 morocco-catastrophe-risk-pipeline
├── collect/                  PART 1 · ingestion service (Cloud Run)
│   ├── config/pipeline.yaml    single source of config (Terraform + Python)
│   ├── src/                    usgs.py · emsc.py · open_meteo.py · storage.py · loader.py · main.py
│   ├── tests/                  21 unit tests
│   └── Dockerfile · cloudbuild.yaml
├── transformation/           PART 2
│   ├── dags/                   Airflow DAG
│   └── dbt/                    sources · curated · marts · business views · snapshots · tests · seeds
├── terraform/                apis.tf · collect.tf · transformation.tf · variables.tf · outputs.tf
└── docs/screenshots/
```

<br/>

<div align="center">

---

✨ *Capstone project · Data Engineering bootcamp* ✨

<sub>🌸 Loubna Badaoui · 2026 🌸</sub>

</div>
