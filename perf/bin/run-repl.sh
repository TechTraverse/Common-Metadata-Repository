#!/bin/bash
# Run the CMR dev-system JVM in the foreground with an nREPL server on port 7888.
# Leave this running (own terminal, or nohup); then run perf/bin/start-cmr.sh.
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/../env.sh"
mkdir -p "$CMR_LOG_DIR"
cd "$CMR_DIR/dev-system"
JVM_OPTS="${CMR_JVM_OPTS:--Xmx12g}" exec lein repl :headless :port 7888 >> "$CMR_LOG_DIR/dev-system.log" 2>&1
