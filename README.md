# RouteWise — The Custom Safety Engine

> **Don't just find the fastest route — build your own definition of a safe route.**

[![CI](https://github.com/Ritvik06-dev/routewise/actions/workflows/ci.yml/badge.svg)](https://github.com/Ritvik06-dev/routewise/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB)
![Next.js](https://img.shields.io/badge/Next.js-16-black)
![LLM](https://img.shields.io/badge/LLM-qwen3%3A4b%20(local)-6E56CF)

![A student at midnight: Fastest scores 23/100, Safest scores 63/100 - same 18 minutes](docs/images/hero.png)

**A student travelling Jayanagar → Bannerughatta at midnight: the fastest route scores 23/100,
the safest 63/100 — and both take 18 minutes.** The safest one passes places that are still open
to eat, which is exactly what she asked for.

---

## The problem

Maps optimise for time and distance. But "safe" means different things to different people:

- a **delivery rider** at night needs open petrol pumps and puncture shops,
- a **student** walking home needs lit streets and places that are still open,
- a **tourist** wants police stations, hospitals and ATMs nearby.

RouteWise lets you **describe what safety means to you in plain language** (English or Hinglish).
A local LLM turns that into a scoring profile, and every candidate route across Bangalore is scored
against it — using what is **open at the moment you would pass it**, not just what exists.

## What it does

1. **You type:** *"I deliver for Swiggy at night on my scooter, I need petrol pumps and puncture shops."*
2. **The AI understands:** delivery rider · two-wheeler · night · needs fuel + repair (4.3 s, on a laptop GPU).
3. **RouteWise compares** the fastest route with the safest one within 30% extra time, and explains
   every point of the score: *"open on the way: fuel | missing: repair"*,
   *"longest stretch with nothing open: 750 m"*, *"street-light tags for 3% of the route — limited data"*.

| Walking at night: +6 min for a far livelier route | Cycling to work: a repair shop on the way |
|---|---|
| ![Walking MG Road to Indiranagar](docs/images/walking.png) | ![Cycling HSR Layout to Koramangala](docs/images/cycling.png) |
| **Safest 80/100**, 65 min for 5.4 km: 152 places open as you pass, longest empty stretch 350 m, 85 CCTV cameras | 5.1 km in 17 min on the `bike` profile, routed through Koramangala's inner lanes, passing an open repair shop |

---

## How it works

```mermaid
flowchart LR
    U["User text<br/>(English / Hinglish)"] --> P["Intent parser<br/>Ollama · qwen3:4b<br/>schema-enforced JSON"]
    P --> S["ScoringProfile<br/>weights + essentials"]
    S --> R["Routing<br/>self-hosted GraphHopper<br/>car · foot · bike<br/>+ safety-biased search"]
    R --> E["Scoring engine<br/>sample every 50 m · ETA<br/>PostGIS lookups · opening hours<br/>VIIRS night lights"]
    S --> E
    E --> A["FastAPI"]
    A --> F["Next.js + MapLibre<br/>Fastest vs Safest cards<br/>colour-coded pins"]
    D[("PostGIS<br/>26k POIs · 30k km roads<br/>Bangalore OSM")] --> E
```

| Layer | What it does | Tech |
|---|---|---|
| **Data** | Bangalore cut from OpenStreetMap (5.0 M nodes, 1.1 M ways) → POIs and roads in PostGIS; satellite night-light grid | osmium, pyosmium, PostGIS, GDAL |
| **Intent parser** | Plain text → typed form (persona, mode, time, 0–3 importance per factor, essential places) | Ollama `qwen3:4b`, Pydantic, JSON-schema constrained decoding |
| **Routing** | Fastest + alternatives, plus a *safety-biased search* that discourages minor lanes | GraphHopper 10.2 (self-hosted), custom models |
| **Scoring** | Samples each route every 50 m with an arrival time, finds what's within 75 m and whether it's open then, scores 7 factors | Python, PostGIS (batched spatial SQL), opening-hours parser |
| **API** | `/parse-intent`, `/routes/compare`, `/geocode`, `/personas`, `/health` | FastAPI |
| **UI** | Prompt + persona chips, place search, comparison cards, map with routes and pins | Next.js 16, React 19, TypeScript, Tailwind, MapLibre GL |

## The safety score

Each route gets a **0–100 score**, a **confidence**, and a per-factor breakdown that adds up to the total.

| Factor | How it's measured |
|---|---|
| **Open places on the way** | Share of 200 m windows that contain at least one place **open at your arrival time** — so 10 evenly spread places beat 20 clustered at the start |
| **No long empty stretches** | Longest gap with nothing open, scored linearly to zero at 3 km |
| **Your essentials** | Did the route pass an open fuel pump / repair shop / pharmacy / … that you asked for? |
| **Street lighting** | OSM `lit` tag where it exists → otherwise VIIRS satellite night brightness (log-scaled) blended with a road-type prior |
| **Main roads** | Share of distance on primary/secondary/trunk roads |
| **CCTV cameras** | Mapped cameras per km — absence counts as *neutral*, because OSM camera mapping is patchy |
| **Transit nearby** | Bus/metro stops in service per km |

Your sentence decides the weights: each factor is rated 0–3 by the LLM and mapped to weights
`0, 1, 2, 4` (each level doubles), so a night rider's profile looks nothing like a tourist's.

### Design decisions that matter

- **"Open when you pass it", not "exists".** Every 50 m sample gets an ETA (with a time-of-day
  traffic factor for motor vehicles), and each nearby place is checked against its opening hours *at that moment*.
- **Missing data ≠ bad data.** OSM has opening hours for only ~10% of places and `lit` tags for
  <1% of residential roads ([data audit](docs/data_audit.md)). Unknowns get neutral values and
  lower a separate **confidence** score instead of silently dragging the score down — and the UI
  says *"limited data"* when that happens.
- **Assumed hours are explicit.** When OSM has no hours, a documented category default is used
  (hospital/police/ATM 24/7, cafés 8–23, …) and counts for half as much in confidence.
- **The LLM never writes weights or formulas.** It only fills a small, typed form; our code turns it
  into weights and routing rules. If the LLM is slow or wrong, a keyword fallback still returns a profile.
- **Search, don't just rank.** Ranking GraphHopper's 2–3 default alternatives often left nothing safer
  to choose. RouteWise also sends a per-request **custom model** that makes residential/service lanes
  up to 0.3× as attractive (scaled by how much *this* user cares about lighting, main roads, gaps and
  open places), then scores that route like any other. A "safest" route may take at most 30% longer.

## The AI layer, measured

The parser was evaluated on **25 hand-labelled sentences** — including Hinglish
(*"raat ko delivery karta hoon, petrol pump aur puncture wala chahiye"*), negation
(*"I don't need petrol, I drive an EV"*) and vague requests — against a no-LLM keyword baseline.
Full report: [`docs/intent_eval.md`](docs/intent_eval.md).

| | Keywords only | qwen3:4b, prompt v1 | **qwen3:4b, prompt v2** |
|---|---|---|---|
| Essentials F1 | 49% | 60% | **97%** |
| Persona | 96% | 76% | **88%** |
| Travel mode | 65% | 100% | 91% |
| Time of day | 22% | 100% | **100%** |
| **Overall** | **66%** | **84%** | **95%** |
| Median latency | — | 4.2 s | **4.3 s** |

The jump from v1 to v2 came from **fixing the schema, not the model**: `essentials` had a default
value, which made it optional, so the 4B model often skipped it. Making it required (and listing
Indian phrasings like *petrol bunk*, *puncture wala*, *chemist*) took essentials F1 from 60% to 97%.

**Why `qwen3:4b` and not `qwen3:8b`:** on an RTX 3050 (6 GB) the 4B model fits fully on the GPU
(~54 tokens/s, ~4.5 s per parse when warm), while the 8B model spills 30% onto the CPU
(~8 tokens/s, ~40 s per parse).

## Data

| Source | Use | Licence |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright) via [Geofabrik](https://download.geofabrik.de/asia/india.html) | Roads, 26k POIs, routing graph | ODbL |
| VIIRS annual night lights 2024 ([Zenodo, 500 m](https://zenodo.org/doi/10.5281/zenodo.7750174)) | Lighting estimate where OSM has no `lit` tag | CC BY 4.0 |
| [OpenFreeMap](https://openfreemap.org) | Map tiles | Open |
| [Geoapify](https://www.geoapify.com) | Place search (free tier, cached) | Attribution |

Lighting thresholds were tuned to Bangalore's actual distribution (9,180 pixels: 10th percentile = 5,
90th percentile = 60) after the first guesses turned out to be off by an order of magnitude.

---

## Run it locally

Requirements: Docker Desktop, Python 3.12+, Node 20+, [Ollama](https://ollama.com), ~8 GB free RAM.

```bash
# 1. Data: Bangalore extract (~518 MB download, then cut to ~42 MB)
mkdir -p data/raw data/processed
curl -L -o data/raw/southern-zone-latest.osm.pbf https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf
docker run --rm -v "$PWD/data:/data" ubuntu:24.04 bash -c "apt-get update -qq && apt-get install -y -qq osmium-tool && osmium extract -b 77.40,12.80,77.85,13.15 /data/raw/southern-zone-latest.osm.pbf -o /data/processed/bangalore.osm.pbf --overwrite"

# 2. Night lights (64 MB) cut to Bangalore
curl -L -o data/raw/viirs_2024.tif "https://zenodo.org/records/17294744/files/nightlights.average_viirs.v21_m_500m_s_20240101_20241231_go_epsg4326_v20250904.tif?download=1"
docker run --rm -v "$PWD/data:/data" ghcr.io/osgeo/gdal:ubuntu-small-latest gdal_translate -projwin 77.40 13.15 77.85 12.80 /data/raw/viirs_2024.tif /data/processed/bangalore_nightlights.tif
docker run --rm -v "$PWD/data:/data" ghcr.io/osgeo/gdal:ubuntu-small-latest gdal_translate -of XYZ /data/processed/bangalore_nightlights.tif /data/processed/bangalore_nightlights.xyz

# 3. GraphHopper jar + services (first start builds the routing graph: a few minutes)
curl -L -o graphhopper/graphhopper-web-10.2.jar https://repo1.maven.org/maven2/com/graphhopper/graphhopper-web/10.2/graphhopper-web-10.2.jar
cp .env.example .env            # then set a password and a free GEOAPIFY_API_KEY
docker compose up -d

# 4. Backend
python -m venv backend/.venv && source backend/.venv/bin/activate   # Windows: backend\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
python backend/scripts/load_osm.py            # POIs + roads into PostGIS
ollama pull qwen3:4b
uvicorn app.api:app --reload --app-dir backend   # http://localhost:8000/docs

# 5. Frontend (second terminal)
cd frontend && npm install && npm run dev        # http://localhost:3000
```

### Tests

```bash
pytest backend -v                 # 93 tests: formulas, engine, intent parsing, API (LLM/routing/DB faked)
python backend/scripts/eval_intent.py --models qwen3:4b   # the 25-case parser evaluation
cd frontend && npm run typecheck
```

## Project structure

```
backend/app/
  routing.py         GraphHopper client (alternatives, custom models)
  safety_routing.py  safety-biased custom model from the user's priorities
  sampling.py        point every 50 m with an ETA
  spatial.py         batched PostGIS lookups (one query per route, not per point)
  hours.py           open-at-time check, OSM hours or documented defaults
  lighting.py        VIIRS grid + road-type prior
  scoring.py         7 factors -> 0-100 score, confidence, breakdown
  intent.py          LLM intent parser with retry + keyword fallback
  engine.py          route -> sample -> lookup -> score; fastest vs safest
  api.py             FastAPI endpoints
frontend/src/        Next.js app: page, map, cards, typed API client (generated from OpenAPI)
docs/                data audit, intent evaluation reports
graphhopper/         routing config (car, foot, bike profiles)
```

## Limitations and future work

- **Data coverage is the ceiling.** Opening hours and street-light tags are sparse in OSM; satellite
  light is 500 m resolution (an area, not a street). Confidence scores make this visible rather than hiding it.
- **No live traffic or crowd data.** Car times use a time-of-day slowdown factor, not real traffic.
- **Persona edge cases:** the 4B model sometimes labels cyclists or late-shift walkers as students
  (6 of 25 eval cases still have a mistake). Idea: only accept a persona with evidence in the text.
  Prompt tuning was stopped at v2 to avoid overfitting the 25 cases — a held-out set comes first.
- **Next:** multi-stop routes ("fuel first, then a café"), avoiding dark zones from the satellite grid,
  clustering pins in dense areas, a hosted demo.

## Credits

Map data © OpenStreetMap contributors (ODbL). Night-light data: Annual VNL V2 (Elvidge et al.),
extended series on Zenodo (CC BY 4.0). Routing by GraphHopper. Map tiles by OpenFreeMap.
