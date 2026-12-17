# RouteWise — The Custom Safety Engine

> Don't just find the fastest route, build your own definition of a safe route.

A web app where a user describes in plain language what "safe" means to them
(e.g. "delivery rider at night, need fuel pumps and repair shops"). A local LLM turns
that into scoring parameters, and the app compares **Fastest vs Safest** routes across
**Bangalore** with an explainable 0–100 safety score.

This is a resume / portfolio project. The owner (Ritvik) is learning as he builds.

---

## Working agreement (read first)

- **Split of work:** Claude writes plumbing (DB/SQL, API wiring, configs, imports, scripts)
  and the **tests**. Core formulas (scoring factors, normalization, weighting, intent→params
  mapping) are left as `TODO(Ritvik)` stubs that raise `NotImplementedError`, with docstrings
  and failing tests. Ritvik implements them until `pytest` passes. Don't fill in a
  `TODO(Ritvik)` function unless he explicitly asks; explain and hint instead.


- Config, boilerplate, Docker and setup scripts: you can fix these directly.
- Keep changes **minimal and scoped** to what was asked. Show what you changed.
- Never edit or print the contents of `.env`. Never commit `data/`, the GraphHopper jar,
  `graph-cache/` or `logs/`.
- Commits are per **phase** (not "day"), e.g. `Phase 4: scoring engine ...`.

## Environment

- **Windows 11, PowerShell, VS Code.** Use PowerShell syntax:
  - `curl.exe` (not `curl`, which is an alias for Invoke-WebRequest)
  - `mkdir a, b, c` (no `mkdir -p`)
  - venv activation: `backend\.venv\Scripts\Activate.ps1`
- Global Python is 3.14, but **always use the project venv** at `backend\.venv`.
- Hardware: 24 GB RAM, RTX 3050 6 GB VRAM.
- Docker Desktop runs PostGIS and GraphHopper.
- Ollama runs natively on Windows. **Default model: `qwen3:4b`** (3.2 GB, 100% GPU,
  ~54 tokens/s, ~4.5 s per parse when warm, ~15 s cold). `qwen3:8b` doesn't fit in 6 GB VRAM
  (30% CPU), runs ~8 tokens/s and takes ~40 s per parse.
- Intent eval (25 labelled cases, `docs/intent_eval.md`): keyword baseline 66% overall;
  qwen3:4b prompt v1 84% (`docs/intent_eval_v1.md`) -> prompt v2 **95%** (essentials F1 97%,
  persona 88%, 4.3 s median). Further prompt tuning would overfit these 25 cases - add a
  held-out set first.

## Services & ports

| Service | How it runs | Port |
|---|---|---|
| PostGIS (`routewise-db`) | `postgis/postgis:16-3.4` in Docker | **5433** on host → 5432 |
| GraphHopper (`routewise-graphhopper`) | `graphhopper-web-10.2.jar` on `eclipse-temurin:21-jre` | **8989** (API + `/maps/` UI), 8990 admin |
| Ollama | native Windows app | 11434 |

GraphHopper 10.2 was chosen over 11.x because 11 needs Java 25.
`graphhopper/config.yml` is the official 10.x `config-example.yml` with three edits:
`datareader.file: /data/bangalore.osm.pbf`, and both `bind_host` values set to `0.0.0.0`
(required inside Docker). Phase 7 added `foot` and `bike` profiles (no elevation) and set
`import.osm.ignored_highways: ""`; two-wheelers use `car`. Changing profiles or encoded values
requires deleting `graphhopper/graph-cache/` so GraphHopper re-imports.

## Common commands

```powershell
cd C:\Users\Ritvik\routewise
backend\.venv\Scripts\Activate.ps1
docker compose up -d
docker compose logs --tail 20 graphhopper      # wait for "Started Server"
curl.exe http://localhost:8989/info

python backend\scripts\load_osm.py             # (re)load POIs + roads into PostGIS
python backend\scripts\audit_coverage.py       # data coverage report
python backend\scripts\test_routing.py         # routing smoke test
uvicorn app.api:app --reload --app-dir backend  # API on :8000, docs at /docs (run from repo root!)
cd frontend; npm run dev                        # UI on :3000 (second terminal)
```

## Repo layout

```
routewise/
├── CLAUDE.md
├── docker-compose.yml          # db + graphhopper
├── .env / .env.example         # POSTGRES_*, OLLAMA_URL, OLLAMA_MODEL
├── data/                       # gitignored
│   ├── raw/southern-zone-latest.osm.pbf     (Geofabrik, ~518 MB)
│   └── processed/bangalore.osm.pbf          (osmium bbox 77.40,12.80,77.85,13.15)
├── backend/
│   ├── requirements.txt        # osmium, psycopg[binary], python-dotenv, httpx
│   ├── sql/001_schema.sql      # pois + roads tables, GIST indexes
│   ├── app/
│   │   ├── db.py               # get_conn() from .env
│   │   ├── routing.py          # GraphHopper client: get_routes(), Route.main_road_share
│   │   ├── hours.py            # is_open(): OSM hours, else assumed category defaults
│   │   ├── sampling.py         # sample_route(): point every 50 m with ETA + slowdown factor
│   │   ├── spatial.py          # find_pois_along(), roads_along(): batched PostGIS lookups
│   │   ├── lighting.py         # VIIRS night-light grid + road-type prior (TODO(Ritvik) formulas)
│   │   ├── scoring.py          # score_route(); formula functions are TODO(Ritvik)
│   │   ├── engine.py           # candidate_routes() + evaluate_trip(); choose_routes() fastest vs safest
│   │   ├── safety_routing.py   # Phase 7: GraphHopper custom model that discourages minor lanes
│   │   ├── stops.py            # Phase 6.7: best open fuel/food/ATM... stop per essential (stop_cost by Ritvik)
│   │   ├── traffic.py          # Phase 6.8: TomTom traffic time for OUR route -> per-route slowdown
│   │   ├── api.py              # FastAPI: /health /personas /parse-intent /geocode /routes/compare
│   │   ├── intent.py           # text -> ParsedIntent (Ollama, schema JSON) -> ScoringProfile
│   │   └── evaluation.py       # grade_case(), set_f1() (TODO(Ritvik)) for the parser eval
│   ├── scripts/
│   │   ├── load_osm.py         # pyosmium → PostGIS
│   │   ├── audit_coverage.py
│   │   ├── test_routing.py
│   │   ├── demo_spatial.py
│   │   ├── demo_scoring.py
│   │   ├── try_intent.py
│   │   └── eval_intent.py      # 25 labelled sentences -> docs/intent_eval.md
│   ├── pytest.ini              # run tests from repo root: pytest backend -v
│   ├── eval/intent_cases.json  # hand-labelled parser test sentences
│   └── tests/
├── graphhopper/                # config.yml (committed); jar, graph-cache/, logs/ ignored
├── docs/data_audit.md
└── frontend/                   # Next.js 16 + React 19 + Tailwind 4 + maplibre-gl 6 (read frontend/AGENTS.md)
    └── src/
        ├── app/page.tsx        # the whole UI: prompt, persona chips, search, cards, map
        ├── lib/api-types.ts    # GENERATED: npm run gen:api (backend must be running)
        ├── lib/api.ts          # typed fetch client + error messages
        ├── lib/format.ts       # labels and number formatting
        ├── lib/theme.ts        # Tactical HUD: day/night map styles + palettes, no-flash boot script
        ├── lib/useMapTheme.ts  # Auto (06:00-18:30 day) / Day / Night, sets <html data-theme>
        ├── lib/useBottomSheet.ts # phone layout: draggable sheet (peek / half / full)
        ├── app/manifest.ts     # PWA manifest; icons in public/icons, app/apple-icon.png
        ├── lib/handoff.ts      # Phase 6.6/6.7: Google Maps URL: stops + checkpoints along our route
        ├── lib/stops.ts        # Phase 6.7: chosen stops (swap / remove), labels, "open till"
        ├── components/StopsPanel.tsx
        ├── components/NavigateButton.tsx
        ├── app/globals.css     # design tokens (CSS vars -> Tailwind: bg-surface, text-accent, readout...)
        └── components/         # PlaceSearch, PersonaChips, IntentSummary, RouteMap (theme-aware,
                                #   swaps tile style in place), ThemeToggle, RouteCard, FactorBars
```

## Data model (PostGIS, SRID 4326)

- `pois(osm_type, osm_id, category, subtype, name, opening_hours, tags jsonb, geom Point)`
  - categories: `medical, pharmacy, police, fuel, ev_charging, food, atm, repair, shop,
    transit (bus_stop / metro / rail), lighting (street_lamp), surveillance`
  - ways (e.g. hospital outlines) are stored as their centroid
- `roads(osm_id, highway, name, lit, oneway, maxspeed, geom LineString)`

## Data audit findings (drive the scoring design)

- Opening hours are rare: food 11.9%, everything else < 9%, police/CCTV 0%.
- `lit` tags are rare: residential 0.6%, primary 14%, trunk 33%; motorways often `lit=no`.
- Counts: food 6,416 · street lamps 6,106 · transit 3,896 · CCTV 2,984 · medical 2,294 ·
  police 148 · EV charging 46.

## Key design rules

1. **The LLM outputs parameters only** (persona, POI weights, factor weights, mode, time,
   max detour), validated by Pydantic with a fallback to persona presets.
   Our code — not the LLM — turns them into GraphHopper custom models.
2. **Missing data ≠ bad.** Every signal is *known good / known bad / unknown*.
   Unknown gets a neutral value and lowers a separate **confidence** score.
3. **Opening hours:** each POI has `hours_source = osm | assumed`. Assumed hours come from
   a documented category default table (hospital/police/ATM 24/7, cafes ~8–23, etc.)
   and count for less than real hours.
4. **Lighting:** OSM `lit` tag → VIIRS night-lights brightness → road-class prior.
5. **GraphHopper wants `[lon, lat]`**; our Python API takes `(lat, lon)`. Watch the order.
6. **GraphHopper has no traffic**, so times are optimistic (6 km in 6 min). Apply a city
   slowdown factor when estimating arrival times for the opening-hours check.
7. All scoring factors are normalized to 0–1 before weighting; final score 0–100 with a
   per-factor breakdown. Never just count POIs: check open-at-ETA and spread along the route
   (20 clustered POIs must score lower than 10 evenly spread).

## Phase status

- [x] **Phase 1** — project skeleton, PostGIS via Docker, Bangalore OSM extract
- [x] **Phase 2** — pyosmium loader into PostGIS, data coverage audit
- [x] **Phase 3** — self-hosted GraphHopper 10.2 + Python routing client with alternatives
- [x] **Phase 4** — scoring engine: route sampling, ETA, PostGIS POI lookup, opening-hours
      check, normalized factors, three-state signals, confidence, VIIRS lighting, pytest
- [x] **Phase 5** — intent parser (Ollama structured output, thinking off, Pydantic,
      25-prompt eval, qwen3:8b vs 4b) + FastAPI (`/parse-intent`, `/routes/compare`,
      `/personas`, `/geocode` via Geoapify, cached)
- [x] **Phase 6** — frontend: Next.js + TypeScript + MapLibre (OpenFreeMap tiles),
      types generated with `openapi-typescript`, persona chips, comparison cards, colored pins
- [x] **Phase 6.5** — mobile bottom sheet, use-my-location, PWA manifest + icons
- [x] **Phase 6.6** — hand off the selected route to Google Maps (waypoints along our route)
- [x] **Phase 6.7** — planned stops: best open place per essential, swap/remove, sent to Google
- [x] **Phase 6.8** — TomTom traffic times (exact route, else area pace); sampling.py factors are the fallback
- [x] **Phase 7** — (done: foot/bike profiles, road-class custom model; not done: dark-zone areas; essential stops done in Phase 6.7) safety-biased routing via GraphHopper custom models (dark-zone areas,
      main-road preference, max detour) + foot/bike profiles
- [ ] **Phase 8** — deploy (Vercel + VM; hosted LLM or preset mode for the demo), README,
      demo video

## Conventions

- Python: type hints, `pathlib`, `psycopg` 3, `httpx`, small functions, tests in `backend/tests`.
- TypeScript (frontend): strict mode, types generated from the FastAPI OpenAPI schema.
- Map pin colors: red = medical, blue = cameras, green = open shops, yellow = fuel/charging.
- Attribution required on the map: "© OpenStreetMap contributors".