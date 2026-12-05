#!/bin/bash
# Add N more listener threads to the indexer's primary index queue in the running JVM.
# (index-queue-listener-count is read when the apps start, and `reset` restores its default of 5.)
HERE="$(cd "$(dirname "$0")" && pwd)"
"$HERE/nrepl.py" "(do (require 'cmr.indexer.services.event-handler 'cmr.message-queue.queue.queue-protocol) (let [sys (get-in user/system [:apps :indexer]) ctx {:system sys} qb (:queue-broker sys)] (dotimes [_ ${1:-27}] (cmr.message-queue.queue.queue-protocol/subscribe qb (cmr.indexer.config/index-queue-name) (fn [m] (cmr.indexer.services.event-handler/handle-ingest-event ctx false m)))) :subscribed))"
