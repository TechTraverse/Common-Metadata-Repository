#!/bin/bash
# Task 4 gate G3: system integration tests covering granule ingest, indexing, deletes and granule
# search, run inside the dev-system JVM. WARNING: these tests reset CMR and delete every indexed
# document. Run only against throwaway Elasticsearch volumes
# (docker compose -p cmr-perf-tests -f perf/compose.yaml up -d). usage: run-t4-tests.sh true|false
HERE="$(cd "$(dirname "$0")" && pwd)"
"$HERE/nrepl.py" - <<CLJ
(do
  (require 'clojure.test)
  (cmr.indexer.config/set-indexer-batch-granule-updates! ${1:-false})
  (println "indexer-batch-granule-updates" (cmr.indexer.config/indexer-batch-granule-updates)
           "linger" (cmr.indexer.config/indexer-batch-linger-ms))
  (let [nss '[cmr.system-int-test.ingest.granule.granule-ingest-test
              cmr.system-int-test.ingest.granule.granule-parent-dependency-test
              cmr.system-int-test.ingest.misc.ingest-lifecycle-integration-test
              cmr.system-int-test.ingest.misc.deleted-granules-index-test
              cmr.system-int-test.indexer.indexer-test
              cmr.system-int-test.search.granule.granule-search-test
              cmr.system-int-test.search.granule.granule-concept-retrieval-test
              cmr.system-int-test.search.granule.granule-spatial-search-test
              cmr.system-int-test.search.granule.granule-temporal-search-test
              cmr.system-int-test.search.granule.granule-sorting-search-test
              cmr.system-int-test.search.granule.granule-psa-search-test
              cmr.system-int-test.search.granule.granule-orbit-search-test
              cmr.system-int-test.search.granule.granule-counts-search-test]
        total (atom {:test 0 :pass 0 :fail 0 :error 0})]
    (doseq [n nss]
      (let [t0 (System/currentTimeMillis)
            out (java.io.StringWriter.)
            r (try (require n)
                   (binding [clojure.test/*test-out* out]
                     (clojure.test/run-tests n))
                   (catch Throwable e {:test 0 :pass 0 :fail 0 :error 1 :ex (str e)}))]
        (swap! total #(merge-with + % (select-keys r [:test :pass :fail :error])))
        (println (format "%-80s tests %3d  passed %5d  failed %d  errors %d  %5.1fs %s"
                         (str n) (:test r) (:pass r) (:fail r) (:error r)
                         (/ (- (System/currentTimeMillis) t0) 1000.0) (or (:ex r) "")))
        (when (pos? (+ (:fail r) (:error r)))
          (println (subs (str out) 0 (min 3000 (count (str out))))))))
    (println "batcher" @cmr.indexer.services.granule-batcher/stats)
    (println "TOTAL" @total)))
CLJ
