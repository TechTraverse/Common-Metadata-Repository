#!/bin/bash
# Start (or restart) all CMR apps inside the running dev-system JVM (see run-repl.sh), with
# the in-memory metadata db and the external Elasticsearch clusters and Redis from
# perf/compose.yaml. Returns when search answers.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
echo "waiting for nREPL on 7888 ..."
until nc -z localhost 7888 2>/dev/null; do sleep 2; done
# The metadata db is in-memory and starts empty, but Elasticsearch keeps its data. Access
# control refuses to bootstrap if its old groups/ACLs are still indexed, so empty those two.
for idx in groups acls; do
  curl -s -o /dev/null -XPOST "localhost:9211/$idx/_delete_by_query?refresh=true" \
    -H 'Content-Type: application/json' -d '{"query":{"match_all":{}}}' || true
done
"$HERE/nrepl.py" "(reset :elastic :external :redis :external)"
# /health reports 503 with the in-memory db (its Oracle check fails), so probe a search instead
until curl -sf "localhost:3003/collections.json?page_size=0" > /dev/null; do sleep 2; done
echo "CMR is up: search http://localhost:3003  ingest http://localhost:3002"
