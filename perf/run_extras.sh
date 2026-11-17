#!/bin/bash
# Variations on the 3M dedicated-index data set, each on the same 21 key queries
# (big box, point, collection-only; with and without 30 days; three production collections).
#   mem-<limit>      container memory limit varied (heap stays 2g): memory-to-data ratio
#   em-ra128         EMULATION: Docker VM disk read-ahead set to Linux's default 128 KB
#                    (Docker Desktop's VM uses 8,192 KB)
#   em-ra128-3000    EMULATION: + reads capped at 3,000 ops/s and 125 MB/s (gp3 baseline)
#   em-ra128-16000   EMULATION: + reads capped at 16,000 ops/s and 1,000 MB/s (gp3 maximum)
# The emulation runs are not part of the main baseline. Read-ahead is restored at the end.
set -e
cd "$(dirname "$0")/.."
ONLY='^(vnp46a1|mod09ga|s1bursts)\.(bigbox|point|none)\.(all|t30)\.ps10$|^(vnp46a1|mod09ga|s1bursts)\.bigbox\.all\.ps0$'
COLLS="vnp46a1 mod09ga s1bursts"
ra() { docker run --rm --privileged alpine sh -c "echo $1 > /sys/block/vda/queue/read_ahead_kb; cat /sys/block/vda/queue/read_ahead_kb"; }
run() { python3 perf/bench.py run --label "$1" --collections $COLLS --only "$ONLY" --cold '.' --cold-repeats 2 --warm-repeats 5 > "perf/logs/run-$1.log" 2>&1; echo "done $1"; }
wait_es() { until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&timeout=60s" > /dev/null; do sleep 1; done; }

for mem in 3g 12g 20g; do
  perf/bin/es-mode.sh bench $mem
  run "mem-$mem"
done
perf/bin/es-mode.sh bench 6g
ra 128
run em-ra128
for spec in 3000:125mb 16000:1000mb; do
  export GRAN_ES_READ_IOPS=${spec%%:*} GRAN_ES_READ_BPS=${spec##*:}
  (cd perf && GRAN_ES_PROCS=4 GRAN_ES_HEAP=2g GRAN_ES_MEM=6g docker compose -f compose.yaml -f compose.throttle.yaml up -d gran-elasticsearch 2>&1 | tail -1)
  wait_es
  docker exec cmr-perf-gran-es cat /sys/fs/cgroup/io.max
  run "em-ra128-$GRAN_ES_READ_IOPS"
done
ra 8192
perf/bin/es-mode.sh bench 6g
echo "extras complete"
