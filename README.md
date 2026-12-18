# Orbit Witness

An ISS monitoring and prediction study built on **ISS Orbit Intelligence**, the original project by **Revaa M, Rishitha R and Harini S**. This edition keeps the eight original pages and adds eight research pages. It is an educational tool for historical analysis. It does not command the ISS or assess flight safety.

## Show it in class

Open **OrbitWitness-Demo.html** in Chrome, Firefox or Edge. It works offline with JavaScript and contains six precomputed Bengaluru replays (three 1998–1999 historical illustrations and three modern cases including a 2026 equal-overlap pass), benchmark tables and methods. No installation or server is needed for this demo.

1. Start on **24 November 1998** with a 30-second slot. Press **Hide later estimate**. Invite the examiner to choose the earlier prediction or the update.
2. Press **Reveal comparison**. The peak moved 216.2 seconds. The earlier slot shares zero seconds with the later geometric pass. The updated slot shares all 30 seconds.
3. Select **4 September 2025** or **22 June 2026** for smaller changes. Try longer camera slots and switch between UTC and IST. An orbit update can move the peak without losing the observation opportunity.
4. Open **Benchmarks** for the wider sample. In the promoted verified evidence run (`evidence/`, `run_id: post_audit_verified`, ±1.0 ms tie tolerance), the updated peak was closer in **580** of 902 matched 2026 passes (prior closer in 312, 10 tied), while camera slot overlap at 30 s was **901 equal, 1 improved, 0 worsened**. Both forecasts occasionally disagree substantially with a later estimate.
5. Use **Methods** to discuss the limits. There are no independent sightings in the dataset. The 1998–1999 examples are epoch-based historical illustrations because release times are unavailable.

**Viva opening**

> Our tracker asks whether an orbit update changes an observer’s decision. We compare the AI flags with an independent rule, replay a pass with and without the update, then measure how much of a planned camera slot overlaps a later estimate. The chart shows where the decision mattered. The benchmark shows how often that pattern held across the archive.

## 3D Interactive Web App (FastAPI + Three.js)

Orbit Witness also ships a full-stack interactive 3D web interface in `web/` powered by the FastAPI + 1 Hz WebSocket backend (`api/`), rendering an offline `world_110m.json` Three.js globe with zero external CDNs and zero mocked science.

| Task | Linux or macOS terminal | Windows Command Prompt |
| --- | --- | --- |
| Offline single-port launch (recommended) | `bash run.sh --web --offline` | `run.bat --web --offline` |
| Live TLE mode (single-port) | `bash run.sh --web` | `run.bat --web` |
| Custom port | `bash run.sh --web --offline --port 8080` | `run.bat --web --offline --port 8080` |
| Two-terminal dev mode | `bash run.sh --web-dev --offline` (or see below) | Terminal 1: `uvicorn` / Terminal 2: `npm --prefix web run dev` |

Open [the 3D mission control console](http://127.0.0.1:8000) after `--web` builds `web/dist/` automatically (requires Node.js/npm for first-time build). For manual two-terminal development:

```bash
# Terminal 1 (FastAPI + 1 Hz WebSocket)
ORBIT_OFFLINE=1 .venv/bin/uvicorn api.server:app --host 127.0.0.1 --port 8000
# Terminal 2 (Vite dev server proxying /api, /ws, /static)
npm --prefix web run dev
```

*(API packages live separately in `requirements-api.txt` so `requirements.txt` and `scripts/ready.py` remain pinned and green.)*

## Run the complete application (Streamlit Console)

Use a 64-bit **CPython 3.12** installation with venv, or uv. Extract the ZIP first. First setup needs internet for Python packages, including a local JPL ephemeris. Launchers create a project-local .venv. No database, GPU, API key or new account is needed. The research pages use the included snapshots. Live retrieval runs only on pages that request current elements.

| Task | Linux or macOS terminal | Windows Command Prompt |
| --- | --- | --- |
| Start | bash run.sh | run.bat |
| Suppress live requests | bash run.sh --offline | run.bat --offline |
| Tests | bash run.sh --test | run.bat --test |
| New benchmark | bash run.sh --benchmark | run.bat --benchmark |

On Windows you can also double-click **run.bat**. PowerShell users can invoke **.\run.bat**. Linux users should run these commands from the extracted OrbitWitness directory. Open [the local console](http://127.0.0.1:8501) and keep the terminal open. Ctrl+C stops it. If the port is busy, use another port with the manual start below.

### Manual setup on Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

On Windows use `py -3.12 -m venv .venv` and `.venv\Scripts\activate.bat` in Command Prompt. All remaining commands in this guide use the active environment from the project root.

## Research pages

| Page | What to do |
| --- | --- |
| Pass replay | Choose either archive, station, pass, minimum elevation and camera window. Compare trajectories and find the instant of greatest angular separation above the mask. Export the sky track. |
| Change review | Inspect model-only, independent-only and overlapping alerts. Change the threshold, inspect score sensitivity, check NASA event links and replay an update. Custom floors carry through to Pass replay alongside the default 0.25 s classification. |
| Timing reliability | Switch between rise, peak and set. Check empirical timing bands by age, camera slot overlap outcomes, peak ties, exclusions, and toggle between retrospective and operational collection-time TEME position disagreement. |
| Stress lab | Select a perturbation, severity and seed. Inspect the changed decisions and the number of discarded rows. |
| Weather & altitude | Compare three height forecasts at each of seven horizons. Inspect correlations and a simplified tangential impulse calculation. |
| Observation planner | Enter two nearby locations and skyline angles or upload a level, full-sphere 2:1 panorama with north on the left. Correct the draft mask. Choose a pass and optional sunlight and cloud constraints. |
| Two-camera lab | Simulate angle noise and clock skew, or enter two calibrated bearings from the same event. Coordinates use north-positive latitude, east-positive longitude and ellipsoidal height. |
| Benchmark report | Inspect measured backend latency, stress results, source checksums and per-year model behaviour. |

The original mission overview, live orbit, historical dynamics, model screening, weather, ground passes, data explorer and architecture remain below these pages. The live cache is separate from the study. Elements older than the 72-hour application policy trigger a labelled snapshot instead of a current prediction. The legacy maps use the included world outline. Network availability still affects live elements.

## Reproduce the analysis

```bash
python -m pip check
python -m pytest -q
python benchmark.py --repeat 50
```

A new run writes to a timestamped directory in **runs**. The bundled **evidence** folder remains unchanged unless promoted explicitly. Set `ORBIT_WITNESS_RUN_DIR=runs/<run_id>` to inspect a specific run in the Streamlit console. Compare scientific rows and counts across runs. Runtime and memory depend on the machine. **evidence/results.json** records input and result hashes, measured workload sizes, environment and timings. **evidence/reference-environment.txt** captures the Linux dependency set. **tests/test_all.py** is the original test suite plus audit regressions. New tests cover geometry, causal backtesting, prior-only features, replay eligibility, file integrity, weather, camera geometry and the interface.

To rebuild the standalone HTML from the reference results run `python build_demo.py` (or pass `--run-dir runs/<run_id>`). The dashboard verifies reference inputs and active run checksums. Keep the reference directory intact. Running `python bootstrap.py` verifies the cached 12-feature baseline and modern fits in memory. The optional `--rebuild-legacy --out runs/<dir> --mode baseline|experimental` flag runs an isolated raw rebuild without overwriting `data/processed/`, `models/`, or `evidence/`. The notebooks use the same local archives in a Python 3.12 kernel. Modified inputs require a separate evidence run and a review of the pinned tests before making new claims.

Read **METHODS.md** before presenting results. **data/witness/provenance.json** and **data/witness/events.csv** contain source links. Never claim a measured physical position accuracy, a mission-confirmed anomaly rate or worldwide novelty from this experiment.
