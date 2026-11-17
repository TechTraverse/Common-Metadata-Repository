#!/bin/bash
# Trimmed Task 2 plan (what was actually run): 12 headline queries, switch off and on,
# 5 cold samples, plain local at 6 GB, then EMULATION with 128 KB read-ahead and reads capped
# at 3,000 ops/s and 125 MB/s. Resumable: finished labels are skipped. Restores read-ahead.
set -e
cd "$(dirname "$0")/.."
H='^(vnp46a1|mod09ga|s1bursts)\.(bigbox|point|none)\.all\.ps10$|^(vnp46a1|mod09ga|s1bursts)\.bigbox\.t30\.ps10$'
COLLS="vnp46a1 mod09ga s1bursts"
ra() { docker run --rm --privileged alpine sh -c "echo $1 > /sys/block/vda/queue/read_ahead_kb; cat /sys/block/vda/queue/read_ahead_kb"; }
sub() {
  for sw in off on; do
    [ -f "perf/results/$1-$sw.done" ] && continue
    rm -f "perf/results/$1-$sw.jsonl"
    PERF_DOCVALUES=$sw python3 perf/bench.py run --label "$1-$sw" --collections $COLLS --only "$H" --cold '.' --cold-repeats 5 --warm-repeats 5 > "perf/logs/run-$1-$sw.log" 2>&1
    touch "perf/results/$1-$sw.done"; echo "done $1-$sw"
  done
}
perf/bin/es-mode.sh bench 6g
sub t2-plain
ra 128
export GRAN_ES_READ_IOPS=3000 GRAN_ES_READ_BPS=125mb
(cd perf && GRAN_ES_PROCS=4 GRAN_ES_HEAP=2g GRAN_ES_MEM=6g docker compose -f compose.yaml -f compose.throttle.yaml up -d gran-elasticsearch 2>&1 | tail -1)
until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&timeout=60s" > /dev/null; do sleep 1; done
docker exec cmr-perf-gran-es cat /sys/fs/cgroup/io.max
sub t2-ra128-3000
ra 8192
perf/bin/es-mode.sh bench 6g
PERF_DOCVALUES=off python3 -c "import sys; sys.path.insert(0,'perf'); import bench; print('switch left', bench.set_switch())"
echo "t2 complete"
