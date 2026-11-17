#!/bin/bash
# Move a collection's granules to its own index using CMR's rebalancing API (bootstrap app).
# Note: bootstrap re-indexes the collection from the metadata db, which here is in-memory and
# does not hold bulk-loaded granules, and finalize deletes the collection's documents from
# 1_small_collections. So granules bulk-loaded before this call are gone afterwards and must
# be bulk-loaded again; the indexer then routes them to the new index.
# usage: perf/bin/separate-index.sh <collection-concept-id>
C=$1
T="Authorization: mock-echo-system-token"
curl -s -XPOST -H "$T" "http://localhost:3006/rebalancing_collections/$C/start?target=separate-index&synchronous=true"; echo
curl -s -H "$T" -H "Accept: application/json" "http://localhost:3006/rebalancing_collections/$C/status"; echo
curl -s -XPOST -H "$T" "http://localhost:3006/rebalancing_collections/$C/finalize"; echo
curl -s -XPOST -H "$T" "http://localhost:3006/caches/refresh/index-names" > /dev/null
curl -s -XPOST -H "$T" "http://localhost:3003/caches/clear-cache" > /dev/null
