#!/bin/bash
# Task 4 latency and refresh-cost matrix at 20 and 100 granules a second. Run from the repo root.
o=${1:-620000}
m(){ python3 perf/t4_matrix.py "$@" --offset $o 2>&1 | python3 -c "
import json,sys
try:
    r=json.loads(sys.stdin.read()); print(r['name'],'p50',r['p50'],'p95',r['p95'],'max',r['max'],'| ok',r['searchable'],'acc',r['accepted'],'/',r['n'],'|',r['delta'],'seg',r['segments_before'],'->',r['segments_after'],'| box',r['search']['box']['p50'],r['search']['box']['p95'],'plain',r['search']['plain']['p50'],r['search']['plain']['p95'])
except Exception as e: print('FAILED', e)"; o=$((o+5000)); sleep 5; }
A="--rate 20 --n 600"
m r20-today-1s $A; m r20-today-200ms $A --interval 200ms; m r20-today-100ms $A --interval 100ms
m r20-batch-200ms $A --batch on --interval 200ms; m r20-batch-bulkrefresh $A --batch on --bulk-refresh on
B="--rate 100 --n 3000 --sample-every 20 --skip on"
m r100-skip-1s $B; m r100-skip-200ms $B --interval 200ms; m r100-skip-100ms $B --interval 100ms
B="--rate 100 --n 3000 --sample-every 20 --batch on"
m r100-batch-1s $B; m r100-batch-200ms $B --interval 200ms; m r100-batch-bulkrefresh $B --bulk-refresh on
