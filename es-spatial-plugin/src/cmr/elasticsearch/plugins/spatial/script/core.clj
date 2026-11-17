(ns cmr.elasticsearch.plugins.spatial.script.core
  (:require
   [cmr.common.util :as u]
   [cmr.spatial.serialize :as srl])
  (:import
    (java.nio ByteBuffer)
    (java.util Map)
    (java.util.function Supplier)
    (org.apache.logging.log4j LogManager)
    (org.apache.lucene.util BytesRef)
    (org.elasticsearch.index.fielddata IndexFieldData
                                       LeafFieldData
                                       SortedBinaryDocValues)
    (org.elasticsearch.index.mapper MappedFieldType
                                    MappedFieldType$FielddataOperation)
    (org.elasticsearch.script DocReader
                              LeafReaderContextSupplier)
    (org.elasticsearch.search.lookup LeafSearchLookup
                                     SearchLookup))
  (:gen-class
   :name cmr.elasticsearch.plugins.SpatialScript
   :extends org.elasticsearch.script.FilterScript
   :constructors {[java.lang.Object
                   java.util.Map
                   org.elasticsearch.search.lookup.SearchLookup
                   org.elasticsearch.script.DocReader]
                  [java.util.Map
                   org.elasticsearch.search.lookup.SearchLookup
                   org.elasticsearch.script.DocReader]}
   :init init
   :state data))

;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;;                         Begin script helper functions                     ;;
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(def ords-bin-field
  "Binary doc-values field holding ords-info and ords packed together. Written by the indexer
  (cmr.indexer.data.concepts.spatial/ords-info-map->ords-bin)."
  "ords-bin")

(defn extract-source-values
  "Extracts arrays from _source natively to bypass Java 17 reflection blocks."
  [source field-name expected-type]
  (let [val (get source field-name)]
    (cond
      (nil? val) nil

      (instance? java.util.List val)
      (case expected-type
        :int    (mapv int val)
        :long   (mapv long val)
        :float  (mapv float val)
        :double (mapv double val)
        :string (mapv str val)
        :bool   (vec val)
        (vec val))

      :else
      (case expected-type
        :int    [(int val)]
        :long   [(long val)]
        :float  [(float val)]
        :double [(double val)]
        :string [(str val)]
        :bool   [val]
        [val]))))

(defn unpack-ords-bin
  "Decodes the ords-bin layout (big-endian 32-bit integers: count of ords-info values, the
  ords-info values, the ords values) into [ords-info ords], two vectors of integers. Returns
  nil if the bytes are not a well formed value."
  [^bytes bs ^long offset ^long length]
  (when (and (>= length 4) (zero? (rem length 4)))
    (let [buf (ByteBuffer/wrap bs (int offset) (int length))
          n-info (.getInt buf)
          n-total (dec (quot length 4))]
      (when (<= 0 n-info n-total)
        (let [read-ints (fn [n]
                          (loop [i 0 acc (transient [])]
                            (if (< i (long n))
                              (recur (inc i) (conj! acc (.getInt buf)))
                              (persistent! acc))))
              ords-info (read-ints n-info)
              ords (read-ints (- n-total n-info))]
          [ords-info ords])))))

(defn- shapes-intersect?
  [ords-info ords intersects-fn]
  ;; Only proceed if BOTH arrays exist and are not empty
  (if (and (seq ords-info) (seq ords))
    (let [shapes (srl/ords-info->shapes ords-info ords)]
      (try
        (if (u/any-true? intersects-fn shapes)
          true
          false)
        (catch Throwable t
          (.error (org.apache.logging.log4j.LogManager/getLogger "cmr_spatial_script") t)
          (throw (ex-info "An exception occurred checking for intersections" {:shapes shapes} t)))))
    ;; If either is missing or empty, safely return false
    false))

(defn doc-intersects?
  [source intersects-fn]
  (shapes-intersect? (extract-source-values source "ords-info" :int)
                     (extract-source-values source "ords" :int)
                     intersects-fn))

(defn doc-values->ords
  "Reads [ords-info ords] for the document from the ords-bin doc values. Returns nil when the
  document has no value there (indexed before the field existed, or it has no shapes), in
  which case the caller falls back to _source."
  [^SortedBinaryDocValues bin-values doc-id]
  (when (.advanceExact bin-values (int doc-id))
    (let [^BytesRef bytes-ref (.nextValue bin-values)]
      (unpack-ords-bin (.bytes bytes-ref) (.offset bytes-ref) (.length bytes-ref)))))

(defn leaf-bin-values
  "The ords-bin doc values for one segment, or nil if the index has no such field."
  ^SortedBinaryDocValues [^SearchLookup lookup context]
  (when context
    (when-let [^MappedFieldType field-type (.fieldType lookup ords-bin-field)]
      (let [^IndexFieldData field-data (.getForField lookup field-type
                                                     MappedFieldType$FielddataOperation/SCRIPT)
            ^LeafFieldData leaf-data (.load field-data context)]
        (.getBytesValues leaf-data)))))

;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;;                         End script helper functions                       ;;
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;;                         Begin script functions                            ;;
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(import 'cmr.elasticsearch.plugins.SpatialScript)

;; Need to override setDocument for more control over lookup
(defn -setDocument
  [^SpatialScript this doc-id]
  (let [data (.data this)]
    (aset ^ints (:doc-id data) 0 (int doc-id))
    (.setDocument ^LeafSearchLookup (:search-lookup data) doc-id)))

(defn -getSource
  [this]
  (let [lookup (-> this .data :search-lookup (.source))
        ;; Unwrap the Lambda FIRST
        source-obj (if (instance? java.util.function.Supplier lookup)
                     (.get ^java.util.function.Supplier lookup)
                     lookup)]
    ;; Now that it is unwrapped, get the raw Java Map
    (.source source-obj)))

(defn- -init [^Object intersects-fn ^Map params ^SearchLookup lookup ^DocReader doc-reader]
  (let [context (when (instance? LeafReaderContextSupplier doc-reader)
                  (.getLeafReaderContext ^LeafReaderContextSupplier doc-reader))
        ;; Script parameter ords-source = "doc-values" selects reading shapes from the ords-bin
        ;; column. Anything else (the default) reads them from _source as before.
        use-doc-values? (= "doc-values" (some-> params (.get "ords-source") str))]
    [[params lookup doc-reader] {:intersects-fn intersects-fn
                                 :search-lookup (.getLeafSearchLookup lookup context)
                                 :doc-id (int-array 1)
                                 :bin-values (when use-doc-values?
                                               (leaf-bin-values lookup context))}]))

(defn -execute [^SpatialScript this]
  (let [data (.data this)
        intersects-fn (:intersects-fn data)
        [ords-info ords] (when-let [bin-values (:bin-values data)]
                           (doc-values->ords bin-values (aget ^ints (:doc-id data) 0)))]
    (if ords-info
      (shapes-intersect? ords-info ords intersects-fn)
      (doc-intersects? (-getSource this) intersects-fn))))

;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;;                         End script functions                              ;;
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
