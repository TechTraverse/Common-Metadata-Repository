#!/bin/bash
# Regression check: run the spatial (and a few neighbouring) system integration tests inside
# the running dev-system JVM. WARNING: these tests reset CMR (providers, collections, and all
# documents in the Elasticsearch indexes). Run them only against an Elasticsearch that holds
# no benchmark data, and re-run perf/setup_collections.py afterwards.
HERE="$(cd "$(dirname "$0")" && pwd)"
"$HERE/nrepl.py" - <<'CLJ'
(do
  (require 'clojure.test)
  (let [nss '[cmr.system-int-test.search.granule.granule-spatial-search-test
              cmr.system-int-test.search.granule.granule-shapefile-search-test
              cmr.system-int-test.search.granule.granule-shapefile-simplification-search-test
              cmr.system-int-test.search.granule.granule-orbit-search-test
              cmr.system-int-test.search.granule.granule-orbit-jruby-bug-test
              cmr.system-int-test.search.granule.granule-search-orbit-equator-crossing-test
              cmr.system-int-test.search.granule.granule-search-test
              cmr.system-int-test.search.granule.granule-temporal-search-test
              cmr.system-int-test.search.granule.granule-sorting-search-test
              cmr.system-int-test.search.granule.granule-search-with-json-query-test
              cmr.system-int-test.search.collection.collection-spatial-search-test
              cmr.system-int-test.search.collection.collection-shapefile-search-test
              cmr.system-int-test.es-spatial-plugin.spatial-plugin-test]
        total (atom {:test 0 :pass 0 :fail 0 :error 0})]
    (doseq [n nss]
      (let [t0 (System/currentTimeMillis)
            r (try (require n)
                   (binding [clojure.test/*test-out* (java.io.StringWriter.)]
                     (clojure.test/run-tests n))
                   (catch Throwable e {:test 0 :pass 0 :fail 0 :error 1 :ex (str e)}))]
        (swap! total #(merge-with + % (select-keys r [:test :pass :fail :error])))
        (println (format "%-85s tests %3d  assertions passed %5d  failed %d  errors %d  %5.1fs %s"
                         (str n) (:test r) (:pass r) (:fail r) (:error r)
                         (/ (- (System/currentTimeMillis) t0) 1000.0) (or (:ex r) "")))))
    (println "TOTAL" @total)))
CLJ
