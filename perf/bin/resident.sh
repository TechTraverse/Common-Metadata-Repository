#!/bin/bash
# Page-cache residency of the files of one or more granule indexes (tools/Resident.java).
# Reads no file data. usage: perf/bin/resident.sh OUT INDEX...
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
out=$1; shift
dirs=""
for i in "$@"; do dirs="$dirs /data/indices/$(curl -s "localhost:9210/_cat/indices/$i?h=uuid" | tr -d '[:space:]')"; done
docker run --rm -v cmr-perf_gran-es-data:/data:ro -v "$HERE/tools:/tools:ro" \
  --entrypoint /usr/share/elasticsearch/jdk/bin/java cmr-elasticsearch:8.19.17 \
  --enable-native-access=ALL-UNNAMED -cp /tools/classes Resident $dirs > "$out"
