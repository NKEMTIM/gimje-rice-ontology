# Deploying to Render (Free Plan)

This guide explains how to push the Gimje Rice-Field CH4 Semantic Web Service to GitHub and deploy it on **Render's Free Plan** (512 MB RAM).

---

## 1. What Is Included vs. Excluded in the Repository

The web application reads **only** the pre-generated RDF files at runtime — it never opens the raw Excel/CSV dataset.

- **Included in Git (required at runtime)**:
  - `app.py`, `requirements.txt`, `render.yaml`, `.gitignore`
  - `ontology/rice_ch4.ttl` (893 triples)
  - `output/data.ttl` (67,146 triples)
  - `output/inferred.ttl` (26,526 triples)
  - `queries/*.rq` (8 preset SPARQL 1.1 queries)
  - `templates/*.html`
  - `static/` (`style.css`, `favicon.svg`, local vendored `chart.umd.min.js`)
  - Documentation & tests (`README.md`, `DEPLOY.md`, `evaluation_report.md`, `docs/ontology_diagram.svg`, `tests/`)
- **Excluded via `.gitignore` (raw dataset NOT pushed to GitHub)**:
  - `input_fields_meta.xlsx`
  - `ch4/` (60 daily CSV files)
  - Anyone wishing to re-run `etl/build_kg.py` or `evaluate.py` can download the original dataset directly from Zenodo:
    - **DOI**: `10.5281/zenodo.17111992` (<https://doi.org/10.5281/zenodo.17111992>)
    - **Creator**: Hyoung Seok Lee, Rural Development Administration, Korea
    - **License**: CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>)

---

## 2. Create a GitHub Repository and Push

From `Rice_Field_Project` in PowerShell:

```powershell
# 1. Initialize Git (if not already initialized)
git init
git branch -M main

# 2. Verify raw dataset files (input_fields_meta.xlsx and ch4/) are ignored
git status
```

Confirm that `input_fields_meta.xlsx` and `ch4/` do **not** appear in `git status`, while `app.py`, `requirements.txt`, `render.yaml`, `ontology/rice_ch4.ttl`, `output/data.ttl`, `output/inferred.ttl`, `queries/`, `templates/`, and `static/` **do** appear.

```powershell
# 3. Stage and commit
git add .
git commit -m "Initial release: Gimje Rice-Field CH4 OWL 2 DL Semantic Web Service"

# 4. Create a new empty repository on GitHub (https://github.com/new),
#    e.g. gimje-rice-ch4-semantic-web, then add remote and push:
git remote add origin https://github.com/<your-username>/gimje-rice-ch4-semantic-web.git
git push -u origin main
```

---

## 3. Deploy on Render as a Web Service (Free Plan)

You can deploy either automatically with `render.yaml` (Blueprint) or manually as a Web Service.

### Option A — Deploy Manually as a Web Service
1. Sign in to <https://dashboard.render.com> and click **New +** → **Web Service**.
2. Connect your GitHub account and select your `gimje-rice-ch4-semantic-web` repository.
3. Configure the service settings:
   - **Name**: `gimje-rice-ch4-semantic-web` (or any name you prefer)
   - **Region**: Choose the region closest to you (e.g., Singapore or Oregon)
   - **Branch**: `main`
   - **Runtime**: `Python 3`
   - **Instance Type**: **Free** (512 MB RAM, 0.1 CPU)
   - **Build Command**:
     ```bash
     pip install -r requirements.txt
     ```
   - **Start Command**:
     ```bash
     uvicorn app:app --host 0.0.0.0 --port $PORT
     ```
4. Under **Advanced** (optional but recommended):
   - **Health Check Path**: `/health`
   - **Environment Variable**: `PYTHON_VERSION` = `3.13.7`
5. Click **Create Web Service**.

### Option B — Deploy via Blueprint (`render.yaml`)
1. In the Render dashboard, click **New +** → **Blueprint**.
2. Select your GitHub repository; Render reads `render.yaml` automatically with the Free plan, build command, start command, and `/health` check pre-filled.
3. Click **Apply** to deploy.

---

## 4. What the First Load Looks Like

1. **Build phase (~30–60 seconds)**:
   - Render installs only the 4 pinned runtime packages from `requirements.txt` (`fastapi`, `uvicorn`, `jinja2`, `rdflib` and their minimal dependencies — no `pandas`, `pyshacl`, `owlrl`, `Owlready2`, or `pytest`).
2. **Immediate port bind & background graph loading (~1 to 3 minutes on Free 0.1 CPU)**:
   - `uvicorn` binds `0.0.0.0:$PORT` in **under 1 second** and starts a single daemon background thread that loads `ontology/rice_ch4.ttl` (893 triples), `output/data.ttl` (67,146 triples), and `output/inferred.ttl` (26,526 triples) sequentially into one merged `rdflib.Graph` (`94,565` triples total) and precomputes summary views.
   - Because Render's Free plan provides ~0.1 CPU core, full cold-start graph loading can take **about 1 to 3 minutes** (compared to ~6 seconds on a full local CPU core).
   - While loading:
     - `/health` immediately returns HTTP `200 OK` with `{"status":"loading","elapsed_seconds":...}` so Render marks the port healthy without timing out.
     - Visitors opening any page (`/`, `/explore`, etc.) see a lightweight **"Knowledge Graph Is Loading..."** page (HTTP `503` with `Retry-After: 5` and `<meta http-equiv="refresh" content="5">`) that refreshes automatically every 5 seconds until ready.
     - `/api/*` and `/download/*` return HTTP `503` JSON (`{"status":"loading",...}`), while `/static/*` and `/favicon.ico` remain available.
   - Measured production memory footprint in a clean venv: **148.0 MB OS RSS at startup**, peaking at **177.7 MB** even when serializing the full merged RDF/XML download (`/download/full.rdf`) — comfortably within Render's 512 MB Free Plan limit.
3. **Health check & live URL**:
   - Once background loading completes, `/health` switches to `{"status":"ok","triples":94565,"plots":60}` and all pages serve the full knowledge graph at `https://<your-service-name>.onrender.com`.
4. **Free-plan idle spin-down**:
   - Render Free Web Services spin down after 15 minutes of inactivity. The first request after an idle period triggers a cold start (**~1 to 3 minutes** on Free CPU); visitors see the auto-refreshing loading page first, and once loaded, all pages, filters, charts, and SPARQL queries respond quickly from RAM.

---

## 5. Quick Local Verification Before Pushing

```powershell
# Test with the exact Render start command and PORT env var:
$env:PORT = "8000"
uvicorn app:app --host 0.0.0.0 --port $env:PORT
```

Verify in your browser:
- `/health` → `{"status":"ok","triples":94565,"plots":60}`
- `/` → shows `893` ontology, `67,146` data, `26,526` inferred, `94,565` total triples
- `/explore` → charts render locally from `/static/chart.umd.min.js` (no external CDN)
- `/inferred`, `/sparql`, `/downloads`, `/quality` → all return `200 OK` with the Zenodo provenance footer
