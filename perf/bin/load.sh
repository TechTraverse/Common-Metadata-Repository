#!/bin/bash
# Bulk load synthetic granules [FROM,TO) of one collection through the indexer's bulk path.
# usage: perf/bin/load.sh <collection-key> <from> <to> [threads]
# collection keys: vnp46a1 mod09ga s1bursts ecol2t gnssro (see perf/collections.edn)
HERE="$(cd "$(dirname "$0")" && pwd)"
P="$(cd "$HERE/.." && pwd)"
"$HERE/nrepl.py" "(do (remove-ns (quote perf-load)) (remove-ns (quote perf-gen)) (load-file \"$P/clj/perf_gen.clj\") (load-file \"$P/clj/perf_load.clj\") (reset! perf-load/perf-dir \"$P\") (perf-load/load! :$1 $2 $3 :chunk 1000 :threads ${4:-10}))"
