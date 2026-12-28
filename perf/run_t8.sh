#!/bin/bash
# Task 8 cold measurement: benchmark box queries on t8_vnp_geo with the spatial script and with a
# geo_shape query in its place. Same emulation and cold reset as Task 7. Needs the copy built
# (t8.py build). Starts the CMR JVM for the standard warm-up if it is not running.
#   caffeinate -i -s perf/run_t8.sh > perf/logs/t8-chain.log 2>&1
set -e
cd "$(dirname "$0")/.."
source perf/env.sh
ra() { docker run --rm --privileged alpine sh -c "echo $1 > /sys/block/vda/queue/read_ahead_kb; cat /sys/block/vda/queue/read_ahead_kb"; }
emu_off() {
  ra 8192; perf/bin/es-mode.sh bench 6g
  until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&wait_for_no_initializing_shards=true&timeout=60s" > /dev/null; do sleep 1; done
}
trap 'emu_off; echo "emulation removed $(date)"' EXIT
if ! curl -sf -o /dev/null "localhost:3003/collections?page_size=0"; then
  nohup caffeinate -i -s perf/bin/run-repl.sh > /dev/null 2>&1 &
  perf/bin/start-cmr.sh
  python3 perf/setup_collections.py
fi
curl -s -o /dev/null -D - 'localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS&bounding_box=-80,-25,-40,5&page_size=0' | grep -i cmr-hits
python3 perf/t8.py requests
ra 128
(cd perf && GRAN_ES_READ_IOPS=3000 GRAN_ES_READ_BPS=125mb GRAN_ES_PROCS=4 GRAN_ES_HEAP=2g GRAN_ES_MEM=6g \
  docker compose -f compose.yaml -f compose.throttle.yaml up -d gran-elasticsearch 2>&1 | tail -1)
until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&wait_for_no_initializing_shards=true&timeout=60s" > /dev/null; do sleep 1; done
docker exec cmr-perf-gran-es cat /sys/fs/cgroup/io.max
python3 perf/t7.py run --dir t8 --label cold --plan perf/plans/t8-cold.json --reset restart > perf/logs/t8-cold.log 2>&1
tail -1 perf/logs/t8-cold.log
echo "t8 cold complete $(date)"
