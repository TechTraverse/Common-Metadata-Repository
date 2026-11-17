#!/bin/bash
# Task 2 measurement plan on the 3M data set (indexes built by the branch, with ords-bin).
# Every configuration is run with the doc-values switch off and on, same index, same process.
#   t2-full-{off,on}      full matrix, plain local, 6 GB, 2 cold samples (off = no-regression
#                         check against Task 1's ded-3M)
#   t2-plain-{off,on}     12 headline queries, plain local, 6 GB, 5 cold samples
#   t2-mem3g-{off,on}     MOD09GA headline queries at a 3 GB container, 5 cold samples
#   t2-ra128-{off,on}     EMULATION: 128 KB read-ahead
#   t2-ra128-16000-*      EMULATION: + 16,000 ops/s and 1,000 MB/s
#   t2-ra128-3000-*       EMULATION: + 3,000 ops/s and 125 MB/s
# Read-ahead is restored to 8,192 KB at the end. Steps already done (results file exists) are
# skipped, so the script can be re-run after an interruption.
set -e
cd "$(dirname "$0")/.."
H='^(vnp46a1|mod09ga|s1bursts)\.(bigbox|point|none)\.all\.ps10$|^(vnp46a1|mod09ga|s1bursts)\.bigbox\.t30\.ps10$'
HM='^mod09ga\.(bigbox|point|none)\.all\.ps10$|^mod09ga\.bigbox\.t30\.ps10$'
COLLS="vnp46a1 mod09ga s1bursts"
ra() { docker run --rm --privileged alpine sh -c "echo $1 > /sys/block/vda/queue/read_ahead_kb; cat /sys/block/vda/queue/read_ahead_kb"; }
wait_es() { until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&timeout=60s" > /dev/null; do sleep 1; done; }
sub() {  # label-prefix regex cold-repeats
  for sw in off on; do
    [ -s "perf/results/$1-$sw.jsonl" ] && continue
    PERF_DOCVALUES=$sw python3 perf/bench.py run --label "$1-$sw" --collections $COLLS --only "$2" --cold '.' --cold-repeats "$3" --warm-repeats 5 > "perf/logs/run-$1-$sw.log" 2>&1
    echo "done $1-$sw"
  done
}
perf/bin/es-mode.sh bench 6g
for sw in off on; do
  [ -s "perf/results/t2-full-$sw.jsonl" ] && continue
  PERF_DOCVALUES=$sw python3 perf/bench.py candidates --label "t2-full-$sw" > "perf/logs/cand-t2-full-$sw.log" 2>&1
  PERF_DOCVALUES=$sw python3 perf/bench.py run --label "t2-full-$sw" --cold-repeats 2 --warm-repeats 5 > "perf/logs/run-t2-full-$sw.log" 2>&1
  echo "done t2-full-$sw"
done
sub t2-plain "$H" 5
perf/bin/es-mode.sh bench 3g
sub t2-mem3g "$HM" 5
perf/bin/es-mode.sh bench 6g
ra 128
sub t2-ra128 "$H" 5
for spec in 16000:1000mb 3000:125mb; do
  export GRAN_ES_READ_IOPS=${spec%%:*} GRAN_ES_READ_BPS=${spec##*:}
  (cd perf && GRAN_ES_PROCS=4 GRAN_ES_HEAP=2g GRAN_ES_MEM=6g docker compose -f compose.yaml -f compose.throttle.yaml up -d gran-elasticsearch 2>&1 | tail -1)
  wait_es
  docker exec cmr-perf-gran-es cat /sys/fs/cgroup/io.max
  sub "t2-ra128-$GRAN_ES_READ_IOPS" "$H" 5
done
ra 8192
perf/bin/es-mode.sh bench 6g
PERF_DOCVALUES=off python3 -c "import sys; sys.path.insert(0,'perf'); import bench; print('switch left', bench.set_switch())"
echo "t2 complete"
