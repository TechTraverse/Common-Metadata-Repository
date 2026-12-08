#!/bin/bash
# Task 5 measurement under the storage emulation (128 KB read-ahead, reads capped at 3,000 ops/s
# and 125 MB/s, 6 GB container): the three VNP46A1 control queries, cold, sent directly to every
# t5_* diagnostic copy and to the real index (plan written by `t5_diag.py plan`).
# Resumable. Restores read-ahead 8192 and removes the cap at the end (also on failure).
set -e
cd "$(dirname "$0")/.."
source perf/env.sh
ra() { docker run --rm --privileged alpine sh -c "echo $1 > /sys/block/vda/queue/read_ahead_kb; cat /sys/block/vda/queue/read_ahead_kb"; }
restore() { ra 8192; perf/bin/es-mode.sh bench 6g; echo "emulation removed"; }
trap restore EXIT
ra 128
(cd perf && GRAN_ES_READ_IOPS=3000 GRAN_ES_READ_BPS=125mb GRAN_ES_PROCS=4 GRAN_ES_HEAP=2g GRAN_ES_MEM=6g \
  docker compose -f compose.yaml -f compose.throttle.yaml up -d gran-elasticsearch 2>&1 | tail -1)
until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&timeout=60s" > /dev/null; do sleep 1; done
docker exec cmr-perf-gran-es cat /sys/fs/cgroup/io.max
python3 perf/t3a.py run --label t5-regr --plan perf/plans/t5-regr.json > perf/logs/t5-regr.log 2>&1
echo "chain complete $(date)"
