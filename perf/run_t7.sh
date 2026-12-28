#!/bin/bash
# Task 7 chain: segment layout, preload and write soaks (see t7.py, t7_soak.py). Run from anywhere:
#   caffeinate -i -s perf/run_t7.sh > perf/logs/t7-chain.log 2>&1
# Resumable (markers in perf/results/t7/.done-*; t3a.py skips recorded samples). Cold measurements
# run under the storage emulation (128 KB read-ahead, reads capped at 3,000 ops/s and 125 MB/s,
# 6 GB container); builds and soaks run without it. Restores read-ahead 8192 and removes the cap
# at the end, also on failure.
set -e
cd "$(dirname "$0")/.."
source perf/env.sh
mkdir -p perf/results/t7 perf/results/t7-post
T="python3 perf/t7.py"
ra() { docker run --rm --privileged alpine sh -c "echo $1 > /sys/block/vda/queue/read_ahead_kb; cat /sys/block/vda/queue/read_ahead_kb"; }
emu_on() {
  ra 128
  (cd perf && GRAN_ES_READ_IOPS=3000 GRAN_ES_READ_BPS=125mb GRAN_ES_PROCS=4 GRAN_ES_HEAP=2g GRAN_ES_MEM=6g \
    docker compose -f compose.yaml -f compose.throttle.yaml up -d gran-elasticsearch 2>&1 | tail -1)
  until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&wait_for_no_initializing_shards=true&timeout=60s" > /dev/null; do sleep 1; done
  docker exec cmr-perf-gran-es cat /sys/fs/cgroup/io.max
}
emu_off() {
  ra 8192; perf/bin/es-mode.sh bench 6g
  until curl -sf "localhost:9210/_cluster/health?wait_for_status=yellow&wait_for_no_initializing_shards=true&timeout=60s" > /dev/null; do sleep 1; done
}
trap 'emu_off; echo "emulation removed $(date)"' EXIT
step() {
  local name=$1; shift
  if [ -f perf/results/t7/.done-$name ]; then echo "== $name already done"; return; fi
  echo "== $name start $(date)"; "$@"; touch perf/results/t7/.done-$name; echo "== $name done $(date)"
}
measure() {   # DIR LABEL SAMPLES RESET INDEX...
  local dir=$1 label=$2 samples=$3 reset=$4; shift 4
  $T plan $label "$@" --samples $samples
  $T run --dir $dir --label $label --plan perf/plans/t7-$label.json --reset $reset > perf/logs/t7-$label.log 2>&1
  tail -1 perf/logs/t7-$label.log
}
builds() { local c=$1 i=$2; shift 2; for v in "$@"; do $T build $c $v $i; done; }
preload_phase() {
  local ix=t7_vnp_ncf_1
  measure t7 pre-none 3 stopped $ix
  $T preload $ix dvd kdd
  measure t7 pre-dvkd 3 stopped $ix
  $T preload $ix dvd kdd kdi tim tip doc
  measure t7 pre-all 3 stopped $ix
  $T preload $ix
}

emu_on
step real measure t7 real 2 restart 1_c2980666614_laads 1_c2202497474_lpcloud
for i in 1 2 3; do
  for c in vnp mod; do
    vs="def floor m1"; [ "$c$i" = vnp1 ] && vs="def floor m1 ncf"
    names=""; for v in $vs; do names="$names t7_${c}_${v}_$i"; done
    if [ ! -f perf/results/t7/.done-lay-$c-$i ]; then
      emu_off
      step build-$c-$i builds $c $i $vs
      emu_on
      step lay-$c-$i measure t7 lay-$c-$i 2 restart $names
    fi
    if [ "$c$i" = vnp1 ]; then
      step del-$c-$i $T delete t7_vnp_def_1 t7_vnp_floor_1 t7_vnp_m1_1
      step preload preload_phase
      step del-ncf $T delete t7_vnp_ncf_1
    elif [ "$c$i" != vnp3 ]; then
      step del-$c-$i $T delete $names
    fi
  done
done
S="t7_vnp_def_3 t7_vnp_floor_3 t7_vnp_m1_3"
if [ ! -f perf/results/t7/.done-soakd ]; then emu_off; fi
step soakd python3 perf/t7_soak.py direct --label soakd --indexes $S --rate 20 --seconds 7200
emu_on
step post measure t7-post post 2 restart $S
step del-vnp-3 $T delete $S
emu_off
step soakc-warm python3 perf/t7_soak.py cmr --label soakc-warm --pool 300 --cycles 4 --rate 5 --skip on --offset 2100000
step soakc python3 perf/t7_soak.py cmr --label soakc --pool 6000 --cycles 24 --rate 20 --skip on --offset 2000000
emu_on
step real-post measure t7-post real-post 2 restart 1_c2980666614_laads
echo "chain complete $(date)"
