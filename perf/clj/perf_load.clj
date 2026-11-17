(ns perf-load
  "Bulk path for loading synthetic granules straight into the granule index.

  It builds no Elasticsearch documents itself. It hands granule concept maps (the shape
  metadata-db returns) to cmr.indexer.services.index-service/bulk-index, the function CMR's
  bootstrap app uses to bulk index granules from the database (bootstrap-app
  .../data/bulk_index.clj), with the indexer context set up the way bootstrap sets it up
  (parent-collection cache). So parsing, field extraction, spatial encoding (ords, MBR, LR),
  index choice and versioning are the indexer's own code. What is skipped compared with the
  ingest API: validation, the metadata-db write and the ingest->indexer message."
  (:require
   [clojure.edn :as edn]
   [cmr.common.cache.in-memory-cache :as mem-cache]
   [cmr.elastic-utils.config :as es-config]
   [cmr.indexer.data.concepts.granule :as g]
   [cmr.indexer.data.elasticsearch :as es]
   [cmr.indexer.services.index-service :as index-service]
   [perf-gen :as gen])
  (:import
   (java.util.concurrent Executors TimeUnit)
   (java.util.concurrent.atomic AtomicLong)))

(def perf-dir (atom nil))

(defn collections []
  (edn/read-string (slurp (str @perf-dir "/collections.edn"))))

(defn coll-spec [k]
  (or (first (filter #(= k (:key %)) (collections)))
      (throw (ex-info (str "unknown collection " k) {}))))

(def read-reals
  (memoize (fn [concept-id]
             (gen/read-real (str @perf-dir "/data/real/" concept-id ".jsonl")))))

(defn reals
  "Real records for a collection spec (the warm-up clone reuses its source's records)."
  [coll]
  (read-reals (or (:clone-of coll) (:concept-id coll))))

(defonce parent-cache (mem-cache/create-in-memory-cache :lru {} {:threshold 2000}))

(defn indexer-context
  "Indexer context as bootstrap builds it for bulk indexing."
  []
  {:system (-> (get-in @(resolve 'user/system) [:apps :indexer])
               (assoc-in [:caches g/parent-collection-cache-key] parent-cache))})

(defn concepts
  "Synthetic granule concepts i in [from,to) for collection key k."
  [k from to]
  (let [coll (coll-spec k)
        rs (reals coll)]
    (mapv #(gen/gen-concept coll rs %) (range from to))))

(defn elastic-docs
  "The documents the bulk path would write for concepts i in [from,to) (nothing is written)."
  [k from to]
  (es/prepare-batch (indexer-context) (concepts k from to) {}))

(defn load!
  "Bulk index synthetic granules i in [from,to) of collection k. chunk = concepts per call to
  the indexer's bulk-index, threads = concurrent calls. Returns a summary map."
  [k from to & {:keys [chunk threads] :or {chunk 1000 threads 6}}]
  (let [ctx (indexer-context)
        coll (coll-spec k)
        rs (reals coll)
        pool (Executors/newFixedThreadPool threads)
        done (AtomicLong. 0)
        indexed (AtomicLong. 0)
        errors (atom [])
        t0 (System/currentTimeMillis)
        total (- to from)]
    (es/set-max-bulk-operations-per-request! 500)
    (doseq [start (range from to chunk)]
      (.submit pool
               ^Runnable
               (fn []
                 (try
                   (let [end (min to (+ start chunk))
                         batch (mapv #(gen/gen-concept coll rs %) (range start end))
                         n (index-service/bulk-index ctx [batch] es-config/gran-elastic-name {})]
                     (.addAndGet indexed n)
                     (let [d (.addAndGet done (- end start))]
                       (when (zero? (mod (quot d chunk) 100))
                         (println (format "%s %d/%d  %.0f docs/s" (name k) d total
                                          (/ d (/ (- (System/currentTimeMillis) t0) 1000.0)))))))
                   (catch Throwable e
                     (swap! errors conj (str start ": " e)))))))
    (.shutdown pool)
    (.awaitTermination pool 48 TimeUnit/HOURS)
    (es/set-max-bulk-operations-per-request! 50)
    (let [secs (/ (- (System/currentTimeMillis) t0) 1000.0)]
      {:collection k :from from :to to :docs-written (.get indexed)
       :seconds secs :docs-per-s (long (/ total (max secs 0.001)))
       :errors (take 5 @errors) :error-count (count @errors)})))

(defn dump-json!
  "Writes synthetic granules i in [from,to) of collection k as JSON lines
  {concept-id, native-id, format, metadata} so they can be ingested through the ingest API."
  [k from to path]
  (with-open [w (clojure.java.io/writer path)]
    (doseq [c (concepts k from to)]
      (.write w (cheshire.core/generate-string
                 (select-keys c [:concept-id :native-id :format :metadata :provider-id])))
      (.write w "\n")))
  (- to from))
