# Data audit — Bangalore OpenStreetMap extract

Generated with `python backend\scripts\audit_coverage.py` on the Phase 1 extract
(bbox 77.40,12.80,77.85,13.15; ~5.0M nodes, 1.1M ways).

## POI coverage

| category | total | with opening hours | % with hours |
|---|---:|---:|---:|
| food | 6,416 | 761 | 11.9% |
| lighting (street lamps) | 6,106 | 13 | 0.2% |
| transit | 3,896 | 2 | 0.1% |
| surveillance (CCTV) | 2,984 | 0 | 0.0% |
| medical | 2,294 | 83 | 3.6% |
| shop | 1,272 | 111 | 8.7% |
| atm | 1,164 | 85 | 7.3% |
| pharmacy | 1,034 | 47 | 4.5% |
| fuel | 725 | 34 | 4.7% |
| repair | 296 | 17 | 5.7% |
| police | 148 | 0 | 0.0% |
| ev_charging | 46 | 1 | 2.2% |

## Road lighting coverage

| highway | km | % with `lit` tag | % `lit=yes` |
|---|---:|---:|---:|
| residential | 18,540 | 0.7% | 0.6% |
| service | 3,782 | 0.3% | 0.3% |
| tertiary | 2,496 | 4.3% | 4.0% |
| footway | 1,301 | 6.5% | 4.7% |
| secondary | 947 | 7.0% | 6.6% |
| track | 943 | 0.1% | 0% |
| primary | 854 | 14.4% | 14.4% |
| trunk | 431 | 33.2% | 33.1% |
| unclassified | 374 | 2.3% | 2.2% |
| path | 289 | 1.2% | 1.0% |
| motorway | 201 | 64.4% | 20.3% |
| living_street | 152 | 0.3% | 0.3% |

## Decisions this drove

1. **Opening hours:** ~90% of POIs have none, so every POI gets `hours_source = osm | assumed`;
   assumed hours come from a documented category table (`backend/app/hours.py`) and count for less.
2. **Lighting:** `lit` tags exist mostly on major roads, so lighting falls back to
   VIIRS night-light brightness and then a road-class prior.
3. **Missing data ≠ bad data:** each signal is known-good / known-bad / unknown; unknowns get a
   neutral value and lower a separate confidence score.
