(ns t4-check
  "Task 4 checks run inside the dev-system JVM through nREPL (perf/bin/nrepl.py):
  drain  - indexer capacity: re-index N saved granule revisions with K threads, single or batch path
  same   - identical documents: single path then batch path for the same revisions, compare what
           Elasticsearch holds after each
  edges  - behaviour at the edges of the batch path"
  (:require
   [cheshire.core :as json]
   [clj-http.client :as http]
   [clojure.string :as string]
   [cmr.elastic-utils.es-helper :as es-helper]
   [cmr.indexer.config :as config]
   [cmr.indexer.data.concept-parser :as cp]
   [cmr.indexer.data.elasticsearch :as es]
   [cmr.indexer.data.index-set :as idx-set]
   [cmr.indexer.services.granule-batcher :as batcher]
   [cmr.indexer.services.index-service :as index-service]
   [cmr.transmit.metadata-db :as mdb])
  (:import
   (java.util.concurrent Executors TimeUnit)))

(def gran-es "http://localhost:9210")

(def options {:ignore-conflict? true :all-revisions-index? false})

(defn ctx
  []
  {:system (get-in @(resolve 'user/system) [:apps :indexer])})

(defn tuples
  "Granule revisions that the (in-memory) metadata db holds, found through the newest documents of
  a granule index: [{:concept-id :revision-id :parent}], at most n, in concept-id order."
  [index n]
  (let [hits (get-in (http/post (str gran-es "/" index "/_search")
                                {:content-type :json :as :json
                                 :body (json/generate-string
                                        {:size (* 2 n) :_source false :version true
                                         :sort [{"revision-date" "desc"}]})})
                     [:body :hits :hits])
        found (mdb/get-concept-revisions (ctx) (mapv (juxt :_id :_version) hits) true)]
    (->> found
         (remove :deleted)
         (map (fn [c] {:concept-id (:concept-id c)
                       :revision-id (:revision-id c)
                       :parent (get-in c [:extra-fields :parent-collection-id])}))
         (sort-by :concept-id)
         (take n)
         vec)))

(defn- run-threads
  "Calls (f item) for every item on k threads. Returns {:ms elapsed :errors [...]}."
  [k items f]
  (let [pool (Executors/newFixedThreadPool k)
        errors (atom [])
        start (System/nanoTime)]
    (doseq [item items]
      (.submit pool ^Runnable (fn []
                                (try
                                  (f item)
                                  (catch Throwable e
                                    (swap! errors conj [(:concept-id item) (.getMessage e)]))))))
    (.shutdown pool)
    (.awaitTermination pool 30 TimeUnit/MINUTES)
    {:ms (/ (- (System/nanoTime) start) 1e6) :errors @errors}))

(defn single!
  [context {:keys [concept-id revision-id]}]
  (index-service/index-concept-by-concept-id-revision-id context concept-id revision-id options))

(defn batch!
  [context {:keys [concept-id revision-id]}]
  (batcher/index-granule-update context concept-id revision-id options))

(defn drain
  "Re-indexes items with k threads through :single or :batch. Returns a result map."
  [path k items]
  (let [context (ctx)
        _ (reset! batcher/stats {:batches 0 :items 0 :max-batch 0})
        {:keys [ms errors]} (run-threads k items (partial (case path :single single! :batch batch!)
                                                          context))]
    (merge {:path path :threads k :n (count items) :ms (Math/round (double ms))
            :per-s (Math/round (double (/ (count items) (/ ms 1000.0))))
            :errors (count errors) :first-error (first errors)
            :linger-ms (config/indexer-batch-linger-ms) :max-size (config/indexer-batch-max-size)}
           (when (= path :batch) @batcher/stats))))

;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; identical documents

(defn es-doc
  "What the granule cluster holds for the concept in each of its target indexes."
  [context {:keys [concept-id revision-id]}]
  (let [concept (first (mdb/get-concept-revisions context [[concept-id revision-id]] true))]
    (vec (for [index (idx-set/get-concept-index-names context concept-id revision-id options concept)]
           (let [r (http/get (str gran-es "/" index "/_doc/" concept-id)
                             {:throw-exceptions false :as :json-string-keys})]
             (select-keys (:body r) ["_index" "_id" "_version" "_seq_no" "_routing" "found" "_source"]))))))

(defn- doc-diff
  [a b]
  (cond
    (not= (count a) (count b)) [:index-count (count a) (count b)]
    :else
    (first
     (for [[x y] (map vector a b)
           :let [d (cond
                     (not (and (get x "found") (get y "found"))) [:not-found]
                     (not= (dissoc x "_seq_no" "_source") (dissoc y "_seq_no" "_source"))
                     [:meta (dissoc x "_source") (dissoc y "_source")]
                     (not= (get x "_source") (get y "_source"))
                     [:source (vec (for [k (set (concat (keys (get x "_source")) (keys (get y "_source"))))
                                         :when (not= (get-in x ["_source" k]) (get-in y ["_source" k]))]
                                     k))]
                     (not (> (get y "_seq_no") (get x "_seq_no")))
                     [:second-write-did-not-happen (get x "_seq_no") (get y "_seq_no")])]
           :when d]
       d))))

(defn same
  "Indexes every item on the single path, reads the documents back, indexes them again on the
  batch path with k threads, reads them back and compares. tamper is an optional function of the
  context applied after the batch write (used to prove the comparison can fail)."
  ([k items] (same k items nil))
  ([k items tamper]
   (let [context (ctx)
         r1 (run-threads 5 items (partial single! context))
         before (mapv (partial es-doc context) items)
         _ (reset! batcher/stats {:batches 0 :items 0 :max-batch 0})
         r2 (run-threads k items (partial batch! context))
         _ (when tamper (tamper context))
         after (mapv (partial es-doc context) items)
         diffs (vec (for [[item a b] (map vector items before after)
                          :let [d (doc-diff a b)]
                          :when d]
                      [(:concept-id item) d]))]
     {:n (count items)
      :by-collection (frequencies (map :parent items))
      :indexes (frequencies (mapcat #(map (fn [d] (get d "_index")) %) after))
      :source-fields (frequencies (mapcat #(map (fn [d] (count (get d "_source"))) %) after))
      :single-errors (:errors r1) :batch-errors (:errors r2)
      :batches @batcher/stats
      :different (count diffs)
      :first-differences (vec (take 5 diffs))})))

(defn tamper-one
  "Rewrites one field of one document directly in Elasticsearch at its current version."
  [item]
  (fn [context]
    (let [[d] (es-doc context item)
          doc (assoc (get d "_source") "granule-ur" "TAMPERED")]
      (http/put (str gran-es "/" (get d "_index") "/_doc/" (:concept-id item))
                {:query-params {:version (get d "_version") :version_type "external_gte"}
                 :content-type :json :body (json/generate-string doc)}))))

;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; edges

(defn- outcome
  [results]
  (mapv #(if (instance? Throwable %) (str "FAILED: " (subs (str (.getMessage ^Throwable %)) 0
                                                          (min 90 (count (str (.getMessage ^Throwable %))))))
             :done)
        results))

(defn- seq-no
  [context item]
  (get (first (es-doc context item)) "_seq_no"))

(defn- version
  [context item]
  (get (first (es-doc context item)) "_version"))

(defn edges
  "two-rev is a granule whose latest revision is 2 or more and is indexed; a b c are other indexed
  granules. Each entry is [what was checked, pass?, detail]."
  [two-rev a b c]
  (let [context (ctx)
        old (assoc two-rev :revision-id (dec (:revision-id two-rev)))
        batch (fn [items opts] (index-service/index-granule-update-batch context items opts))
        check (fn [label pass? detail] [label (boolean pass?) detail])]
    [(let [sa (seq-no context a) v (version context two-rev)
           r (outcome (batch [old a] options))]
       (check "older revision after newer: ignored, batch-mate written, newer version kept"
              (and (= r [:done :done]) (> (seq-no context a) sa) (= v (version context two-rev)))
              {:results r :version-kept (version context two-rev)}))
     (let [r (outcome (batch [old a] (assoc options :ignore-conflict? false)))]
       (check "same with conflicts not ignored: only the older revision fails"
              (and (string/starts-with? (str (first r)) "FAILED") (= :done (second r)))
              r))
     (let [sa (seq-no context a) sb (seq-no context b)
           orig es/parsed-concept->elastic-doc
           r (with-redefs [es/parsed-concept->elastic-doc
                           (fn [cx concept parsed]
                             (cond-> (orig cx concept parsed)
                               (= (:concept-id concept) (:concept-id b))
                               (assoc :start-date "not a date")))]
               (outcome (batch [a b c] options)))]
       (check "document Elasticsearch rejects: only its own message fails"
              (and (= :done (first r)) (string/starts-with? (str (second r)) "FAILED")
                   (= :done (nth r 2)) (> (seq-no context a) sa) (= sb (seq-no context b)))
              r))
     (let [missing {:concept-id (:concept-id a) :revision-id 999}
           r (outcome (batch [missing b] options))]
       (check "concept revision missing from metadata db: only its own message fails"
              (and (string/starts-with? (str (first r)) "FAILED") (= :done (second r)))
              r))
     (let [sa (seq-no context a) sb (seq-no context b)
           orig cp/parse-concept
           expire (fn [f]
                    (with-redefs [cp/parse-concept
                                  (fn [cx concept]
                                    (cond-> (orig cx concept)
                                      (= (:concept-id concept) (:concept-id a))
                                      (assoc-in [:data-provider-timestamps :delete-time]
                                                (clj-time.core/date-time 2020 1 1))))]
                      (f)))
           r (expire #(outcome (batch [a b] options)))
           batch-wrote? (> (seq-no context a) sa)
           s2 (seq-no context a)
           _ (expire #(single! context a))
           single-wrote? (> (seq-no context a) s2)]
       (check "delete time in the past: not written, message done (same as the single path)"
              (and (= r [:done :done]) (not batch-wrote?) (not single-wrote?) (> (seq-no context b) sb))
              {:results r :batch-wrote? batch-wrote? :single-wrote? single-wrote?}))
     (let [dead-es (assoc-in context [:system :gran-elastic :conn :uri] "http://localhost:9")
           r (outcome (index-service/index-granule-update-batch dead-es [a b c] options))
           thrown (try (batch! dead-es a) :returned (catch Throwable e :threw))]
       (check "Elasticsearch unreachable: every message fails, and the listener call throws"
              (and (every? #(string/starts-with? (str %) "FAILED") r) (= :threw thrown))
              {:results r :listener thrown}))
     (let [dead-mdb (assoc-in context [:system :metadata-db-connection :port] 9)
           r (try (batch! dead-mdb a) :returned (catch Throwable e :threw))]
       (check "metadata db unreachable: the listener call throws" (= :threw r) r))]))
