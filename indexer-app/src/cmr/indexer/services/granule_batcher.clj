(ns cmr.indexer.services.granule-batcher
  "Collects granule update messages from the queue listener threads into batches and indexes each
  batch with cmr.indexer.services.index-service/index-granule-update-batch.

  A listener thread calls index-granule-update and waits there until the batch holding its
  message has been written. It returns normally only when Elasticsearch has answered for its own
  document, and throws if that document failed, so a message is acknowledged or retried by the
  queue exactly as on the single path. Nothing is acknowledged while it is only held in memory."
  (:require
   [cmr.common.log :refer [error info]]
   [cmr.common.services.errors :as errors]
   [cmr.indexer.config :as config]
   [cmr.indexer.services.index-service :as index-service])
  (:import
   (java.util ArrayList)
   (java.util.concurrent LinkedBlockingQueue TimeUnit)))

(defonce ^:private ^LinkedBlockingQueue pending
  (LinkedBlockingQueue.))

(defonce ^:private worker
  (atom nil))

(defonce ^{:doc "Counters for measurement: batches flushed and items in them."} stats
  (atom {:batches 0 :items 0 :max-batch 0}))

(defn- take-batch
  "Blocks for the first waiting item, then adds what arrives within the linger time, up to the
  maximum batch size."
  []
  (let [max-size (max 1 (config/indexer-batch-max-size))
        linger-ns (* 1000000 (config/indexer-batch-linger-ms))
        batch (ArrayList.)]
    (.add batch (.take pending))
    (when (pos? linger-ns)
      (let [deadline (+ (System/nanoTime) linger-ns)]
        (loop []
          (when (< (.size batch) max-size)
            (let [remaining (- deadline (System/nanoTime))]
              (when (pos? remaining)
                (when-let [item (.poll pending remaining TimeUnit/NANOSECONDS)]
                  (.add batch item)
                  (recur))))))))
    (when (< (.size batch) max-size)
      (.drainTo pending batch (- max-size (.size batch))))
    (vec batch)))

(defn- flush-batch
  "Indexes the batch and gives every waiting listener its own result."
  [batch]
  (let [results (try
                  ;; All items come from the same indexer system and carry the same options.
                  (index-service/index-granule-update-batch
                   (:context (first batch)) batch (:options (first batch)))
                  (catch Throwable e
                    (error e "Granule index batch failed; every message in it will be retried.")
                    (repeat (count batch) e)))]
    (swap! stats (fn [{:keys [batches items max-batch]}]
                   {:batches (inc batches)
                    :items (+ items (count batch))
                    :max-batch (max max-batch (count batch))}))
    (doseq [[item result] (map vector batch results)]
      (deliver (:result item) (or result ::done)))))

(defn- run-worker
  []
  (loop []
    (try
      (flush-batch (take-batch))
      (catch InterruptedException e
        (throw e))
      (catch Throwable e
        (error e "Granule index batcher failed outside a batch.")))
    (recur)))

(defn- ensure-worker
  []
  (when-not @worker
    (locking worker
      (when-not @worker
        (info "Starting granule index batcher.")
        (reset! worker (doto (Thread. ^Runnable run-worker "granule-index-batcher")
                         (.setDaemon true)
                         (.start)))))))

(defn index-granule-update
  "Indexes the granule revision as part of a batch. Returns when it has been written (or its
  version conflict ignored); throws if it could not be."
  [context concept-id revision-id options]
  (when-not concept-id
    (errors/throw-service-error
     :bad-request
     (format "Concept-id %s cannot be null" concept-id)))
  (ensure-worker)
  (let [result (promise)]
    (.put pending {:context context
                   :concept-id concept-id
                   :revision-id revision-id
                   :options options
                   :result result})
    (let [outcome (deref result (config/indexer-batch-wait-timeout-ms) ::timeout)]
      (cond
        (= ::timeout outcome)
        (errors/internal-error!
         (format "Timed out waiting for the index batch holding %s revision %s"
                 concept-id revision-id))

        (instance? Throwable outcome)
        (throw outcome)

        :else nil))))
