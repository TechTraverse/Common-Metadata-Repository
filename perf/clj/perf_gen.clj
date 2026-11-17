(ns perf-gen
  "Deterministic generator of synthetic UMM-G granules from harvested real ones.

  Synthetic granule i of a collection is derived from real record (i mod R), R = number of
  harvested real records. What changes, and nothing else:
    - GranuleUR: real UR + \"_s<i>\"  (also used as native-id)
    - TemporalExtent: start moved to a uniformly random day in [t0,t1) keeping the real time of
      day and the real duration (RangeDateTime) or instant (SingleDateTime)
    - geometry: unchanged in :fixed mode; in :shift mode all longitudes moved by one random
      offset per granule that keeps every ordinate inside [-180,180]
  Everything else (attributes, URLs, platforms, orbit domains, sizes) is the real record's.
  The random stream for granule i depends only on (seed, i), so any prefix 0..N-1 is the same
  data regardless of how much is generated, and scales are nested."
  (:require
   [cheshire.core :as json]
   [clojure.java.io :as io]
   [clojure.walk :as walk])
  (:import
   (java.time Duration Instant LocalTime ZoneOffset)
   (java.time.temporal ChronoUnit)
   (java.util SplittableRandom)))

(def seed 20261117)

(defn read-real
  "Reads harvested granules (one production umm_json item per line). Returns a vector of
  {:umm <map with string keys> :format <umm-json mime type with version>}."
  [path]
  (with-open [r (io/reader path)]
    (->> (line-seq r)
         (mapv (fn [line]
                 (let [{:strs [umm]} (json/parse-string line)
                       v (get-in umm ["MetadataSpecification" "Version"])]
                   {:umm umm
                    :format (str "application/vnd.nasa.cmr.umm+json;version=" v)}))))))

(defn- rnd ^SplittableRandom [^long i]
  ;; one independent stream per granule index
  (SplittableRandom. (+ (* 1000003 (long seed)) (* 7919 i))))

(defn- shift-instant
  "Moves instant string s to day `day` (an Instant at 00:00Z) keeping its time of day."
  [^Instant day ^String s]
  (let [inst (Instant/parse s)
        tod (.toNanoOfDay (LocalTime/from (.atOffset inst ZoneOffset/UTC)))]
    (.plusNanos day tod)))

(defn- new-temporal
  [temporal ^Instant day]
  (cond
    (get temporal "RangeDateTime")
    (let [{:strs [BeginningDateTime EndingDateTime]} (get temporal "RangeDateTime")
          b (shift-instant day BeginningDateTime)]
      (assoc temporal "RangeDateTime"
             (cond-> {"BeginningDateTime" (str b)}
               EndingDateTime
               (assoc "EndingDateTime"
                      (str (.plus b (Duration/between (Instant/parse BeginningDateTime)
                                                      (Instant/parse EndingDateTime))))))))
    (get temporal "SingleDateTime")
    (assoc temporal "SingleDateTime" (str (shift-instant day (get temporal "SingleDateTime"))))
    :else temporal))

(defn- lon-keys? [k] (contains? #{"Longitude" "WestBoundingCoordinate" "EastBoundingCoordinate"} k))

(defn- lon-range
  "[min max] of every longitude in a Geometry map."
  [geometry]
  (let [lons (atom [])]
    (walk/postwalk (fn [x]
                     (when (map? x)
                       (doseq [[k v] x :when (and (lon-keys? k) (number? v))]
                         (swap! lons conj (double v))))
                     x)
                   geometry)
    (when (seq @lons) [(apply min @lons) (apply max @lons)])))

(defn- shift-geometry
  [geometry ^double u]
  (if-let [[^double lo ^double hi] (lon-range geometry)]
    (let [dmin (- -180.0 lo)
          dmax (- 180.0 hi)
          d (+ dmin (* u (- dmax dmin)))
          ;; 7 decimals = the precision CMR stores ordinates at
          round7 (fn [^double x] (/ (Math/rint (* x 1.0e7)) 1.0e7))]
      (walk/postwalk (fn [x]
                       (if (map? x)
                         (reduce-kv (fn [m k v]
                                      (assoc m k (if (and (lon-keys? k) (number? v))
                                                   (max -180.0 (min 180.0 (round7 (+ (double v) d))))
                                                   v)))
                                    {} x)
                         x))
                     geometry))
    geometry))

(defn gen-umm
  "Synthetic UMM-G map (string keys) number i for collection spec `coll` from real records."
  [{:keys [mode t0 t1 short-name]} reals ^long i]
  (let [{:keys [umm]} (nth reals (mod i (count reals)))
        r (rnd i)
        t0 (.truncatedTo (Instant/parse t0) ChronoUnit/DAYS)
        days (.between ChronoUnit/DAYS t0 (Instant/parse t1))
        day (.plus t0 (long (.nextInt r (int days))) ChronoUnit/DAYS)
        u (.nextDouble r)]
    (cond-> (-> umm
                (update "GranuleUR" str "_s" i)
                (update "TemporalExtent" new-temporal day))
      ;; only for the warm-up clone collection
      short-name
      (assoc-in ["CollectionReference" "ShortName"] short-name)
      (= mode :shift)
      (update-in ["SpatialExtent" "HorizontalSpatialDomain" "Geometry"] shift-geometry u))))

(defn gen-concept
  "Granule concept map in the shape metadata-db returns, for synthetic granule i."
  [{:keys [concept-id provider seq-base] :as coll} reals ^long i]
  (let [umm (gen-umm coll reals i)
        ur (get umm "GranuleUR")]
    {:concept-type :granule
     :concept-id (str "G" (+ (long seq-base) i) "-" provider)
     :revision-id 1
     :native-id ur
     :provider-id provider
     :format (:format (nth reals (mod i (count reals))))
     :metadata (json/generate-string umm)
     :revision-date "2026-11-17T00:00:00.000Z"
     :created-at "2026-11-17T00:00:00.000Z"
     :deleted false
     :extra-fields {:parent-collection-id concept-id
                    :granule-ur ur
                    :delete-time nil}}))
