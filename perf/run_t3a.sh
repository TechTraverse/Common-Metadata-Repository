#!/bin/bash
# Task 3a measurement chain under the storage emulation (RA KB read-ahead, default 128, reads capped at
# 3,000 ops/s and 125 MB/s, 6 GB container). Resumable: t3a.py skips recorded samples.
# Restores read-ahead 8192 and removes the cap at the end (also on failure).
set -e
cd "$(dirname "$0")/.."
source perf/env.sh
ra() { docker run --rm --privileged alpine sh -c "echo $1 > /sys/block/vda/queue/read_ahead_kb; cat /sys/block/vda/queue/read_ahead_kb"; }
restore() { ra 8192; perf/bin/es-mode.sh bench 6g; echo "emulation removed"; }
trap restore EXIT
ra ${RA:-128}
(cd perf && GRAN_ES_READ_IOPS=3000 GRAN_ES_READ_BPS=125mb GRAN_ES_PROCS=4 GRAN_ES_HEAP=2g GRAN_ES_MEM=6g \
  docker compose -f compose.yaml -f compose.throttle.yaml up -d gran-elasticsearch 2>&1 | tail -1)
until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&timeout=60s" > /dev/null; do sleep 1; done
docker exec cmr-perf-gran-es cat /sys/fs/cgroup/io.max
for p in ${PLANS:-main q2 q4}; do
  echo "plan $p start $(date)"
  python3 perf/t3a.py run --label t3a-$p --plan perf/plans/t3a-$p.json > perf/logs/t3a-$p.log 2>&1
  echo "plan $p done $(date)"
done
echo "chain complete $(date)"
