#!/bin/bash
# Per-field byte layout of every segment of a granule index (tools/Layout.java), read-only,
# in a helper container. usage: perf/bin/layout.sh INDEX > results/t3a-layout-INDEX.jsonl
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
uuid=$(curl -s "localhost:9210/_cat/indices/$1?h=uuid" | tr -d '[:space:]')
docker run --rm -v cmr-perf_gran-es-data:/data:ro -v "$HERE/tools:/tools:ro" --entrypoint sh \
  cmr-elasticsearch:8.19.17 -c "for s in /data/indices/$uuid/*/index; do
    /usr/share/elasticsearch/jdk/bin/java -cp '/tools/classes:/usr/share/elasticsearch/lib/*' Layout \$s; done" 2>/dev/null
