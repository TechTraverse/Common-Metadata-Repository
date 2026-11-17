# perf/ — spatial search baseline harness

Everything needed to run CMR `master` locally, load real-shaped granule data at scale and
measure the slow spatial query shapes cold and warm. Nothing here changes CMR behaviour; no
file outside `perf/` is modified. Results and method are written up in
`refactor/01-baseline.md` (research notes folder).

All commands are run from the repository root.

## One command per step

| # | Step | Command |
|---|---|---|
| 0 | Tools (once) | `brew install openjdk@17 leiningen maven` ; Docker running |
| 1 | Build CMR and the spatial plugin (once, about 6 min) | `source perf/env.sh && cmr setup profile && cmr setup dev` |
| 2 | Start Redis and both Elasticsearch clusters | `docker compose -f perf/compose.yaml up -d --build` |
| 3 | Start the CMR JVM (leave running; own terminal) | `perf/bin/run-repl.sh` |
| 4 | Start all CMR apps in that JVM | `perf/bin/start-cmr.sh` |
| 5 | Providers, guest ACLs, collections (after every CMR start) | `python3 perf/setup_collections.py` |
| 6 | End-to-end proof: ingest one granule, find it spatially | `(cd perf && python3 e2e_check.py)` |
| 7 | Regression tests (wipes all CMR data, see below) | `perf/bin/run-spatial-tests.sh` |
| 8 | Harvest real granules from production (already done; 276 requests) | `perf/harvest/harvest_all.sh` |
| 9 | Make harvested records ingestable locally | `python3 perf/prepare_real.py` |
| 10 | Check bulk path = ingest API path | `python3 perf/verify_bulk.py 40 0` |
| 11 | Give a collection its own index | `perf/bin/separate-index.sh C2980666614-LAADS` |
| 12 | Bulk load granules `[from,to)` of a collection | `perf/bin/es-mode.sh load && perf/bin/load.sh vnp46a1 0 1000000` |
| 13 | Put Elasticsearch in benchmark size | `perf/bin/es-mode.sh bench 6g` |
| 14 | Count candidates per query | `python3 perf/bench.py candidates --label L` |
| 15 | Timing run, cold and warm | `python3 perf/bench.py run --label L` |
| 16 | Tables for the report | `python3 perf/report.py L` |
| 17 | Ingest-to-searchable baseline | `python3 perf/ingest_latency.py --label L` |
| 18 | One scale step: load, settle, candidates, timing | `perf/run_series.sh ded-3M 3 vnp46a1:1000000:3000000 ...` |
| 19 | Memory-ratio and storage-emulation variations | `perf/run_extras.sh` |
| 20 | Fit of time against script candidates and hits | `python3 perf/analyze.py ded-1M` |

## What runs where

- `perf/compose.yaml`: Redis (6379), non-granule Elasticsearch (9211), granule Elasticsearch
  (9210), both Elasticsearch 8.19.17 with the `cmr_spatial` plugin built by step 1. Data in
  named Docker volumes. The granule cluster's container memory limit is the knob for the
  memory-to-data ratio (`perf/bin/es-mode.sh bench <limit>`).
- CMR itself: `dev-system`, all eight apps in one JVM, in-memory metadata db, nREPL on 7888.
  Search is on 3003, ingest 3002, bootstrap 3006, access control 3011. Log:
  `perf/logs/dev-system.log`.
- `perf/bin/nrepl.py 'clojure code'` evaluates code in that JVM (how the loader is driven).

## Things that will bite

- Java: Homebrew's `lein` picks the newest JDK on the machine. `source perf/env.sh` pins 17.
- `/health` on any app returns 503 in this mode (the in-memory db fails the Oracle check).
  The system is fine; probe a search instead.
- The metadata db is in-memory and Elasticsearch is not. After a CMR restart run step 5 again
  (same concept ids, so the indexes still match). `start-cmr.sh` empties the `groups` and
  `acls` indexes first, otherwise access control refuses to start.
- Bulk-loaded granules exist only in Elasticsearch. JSON/ATOM searches work; formats that
  fetch the metadata body (umm_json, echo10, native) do not for those granules.
- `run-spatial-tests.sh` resets CMR: it deletes every document in both clusters. Run it before
  loading data or against empty volumes.
- `separate-index.sh` deletes the collection's documents from `1_small_collections`
  (CMR's finalize step). Load after it, not before.
- Do not kill the shell that started `run-repl.sh`; the JVM dies with it.
- Docker Desktop's VM reads ahead 8,192 KB per disk read, so on NVMe a cold query loads most of
  an index in a second or two and cold penalties look small. `run_extras.sh` sets 128 KB
  (Linux default) and caps read rate for its emulation runs, then restores 8,192.
- Keep the Mac awake for long runs (`caffeinate -i -s <command>`); a closed lid hibernates it.

## Files

| Path | Purpose |
|---|---|
| `env.sh` | JAVA_HOME (17), PATH, log dir |
| `compose.yaml` | Redis + 2 Elasticsearch, memory limit knob |
| `compose.throttle.yaml` | Override that caps the granule cluster's disk reads (emulation only) |
| `collections.edn` | The test collections and the generator settings for each |
| `harvest/` | Polite production client, harvest scripts (`polite.py` enforces the request rules) |
| `prepare_real.py` | Two field removals so real records pass local ingest validation |
| `setup_collections.py` | Providers, ACLs, collections through CMR's APIs |
| `clj/perf_gen.clj` | Deterministic generator: synthetic granule `i` from real record `i mod R` |
| `clj/perf_load.clj` | Bulk path: hands concepts to the indexer's own `bulk-index` |
| `verify_bulk.py` | Bulk-written document = API-written document, field by field |
| `queries.py` | The query set |
| `bench.py` | Candidate counting and cold/warm timing |
| `ingest_latency.py` | Ingest-to-searchable baseline |
| `report.py`, `analyze.py` | Markdown tables and least-squares fit from results |
| `run_series.sh`, `run_extras.sh` | Drivers for a scale step and for the variations |
| `results/` | Raw results (`*.jsonl`, `*.candidates.json`), committed |
| `data/`, `logs/` | Harvested data, generated files, logs (git-ignored; `data/harvest/requests.jsonl` is the production request log) |
