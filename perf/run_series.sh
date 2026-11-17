#!/bin/bash
# One scale step of the dedicated-index series: load every collection up to its target for this
# step, settle, count candidates, run the timing pass.
# usage: perf/run_series.sh <label> <cold-repeats> key:from:to [key:from:to ...]
# e.g.   perf/run_series.sh ded-1M 2 vnp46a1:0:1000000 mod09ga:0:1000000
set -e
cd "$(dirname "$0")/.."
LABEL=$1; COLD=$2; shift 2
KEYS=()
perf/bin/es-mode.sh load
for spec in "$@"; do
  IFS=: read -r k from to <<< "$spec"
  KEYS+=("$k")
  [ "$from" = "$to" ] || perf/bin/load.sh "$k" "$from" "$to" 12 | tail -1
done
curl -s -XPOST localhost:9210/_refresh > /dev/null
perf/bin/es-mode.sh bench "${GRAN_MEM:-6g}"
# let background merges finish so every run sees a settled index
until [ "$(curl -s 'localhost:9210/_cat/thread_pool/force_merge,merge?h=active' | paste -sd+ - | bc)" = "0" ] \
   && [ "$(curl -s 'localhost:9210/_nodes/stats/indices/merges' | python3 -c 'import json,sys; print(list(json.load(sys.stdin)["nodes"].values())[0]["indices"]["merges"]["current"])')" = "0" ]; do sleep 5; done
curl -s 'localhost:9210/_cat/indices?h=index,pri,docs.count,store.size&s=index'
python3 perf/bench.py candidates --label "$LABEL" --collections "${KEYS[@]}" > "perf/logs/cand-$LABEL.log" 2>&1
python3 perf/bench.py run --label "$LABEL" --collections "${KEYS[@]}" --cold-repeats "$COLD" --warm-repeats 5 > "perf/logs/run-$LABEL.log" 2>&1
echo "done $LABEL"
