#!/bin/bash
# Recreate the granule Elasticsearch container with a given size. Data is kept (named volume).
# usage: perf/bin/es-mode.sh load            12 CPUs, 4g heap, 12g container (bulk loading)
#        perf/bin/es-mode.sh bench [MEM]     4 CPUs, 2g heap, MEM container limit (default 6g)
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE/.."
case "$1" in
  load)  export GRAN_ES_PROCS=12 GRAN_ES_HEAP=4g GRAN_ES_MEM=12g ;;
  bench) export GRAN_ES_PROCS=4 GRAN_ES_HEAP=${3:-2g} GRAN_ES_MEM=${2:-6g} ;;
  *) echo "usage: $0 load | bench [MEM] [HEAP]"; exit 1 ;;
esac
docker compose up -d gran-elasticsearch 2>&1 | tail -1
until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&timeout=60s" > /dev/null; do sleep 1; done
docker inspect cmr-perf-gran-es --format 'gran-es: mem limit {{.HostConfig.Memory}} bytes, nanoCPUs {{.HostConfig.NanoCpus}}'
