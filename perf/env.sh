# Source this before any lein/cmr command: `source perf/env.sh`
# CMR needs Java 17; Homebrew's lein otherwise picks the newest JDK on the machine.
export JAVA_HOME=/opt/homebrew/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home
export JAVA_CMD="$JAVA_HOME/bin/java"
export CMR_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
export PATH="$JAVA_HOME/bin:$CMR_DIR/bin:$PATH"
export CMR_LOG_DIR="$CMR_DIR/perf/logs"
