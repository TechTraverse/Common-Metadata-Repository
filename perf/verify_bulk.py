#!/usr/bin/env python3
"""Check that the bulk path writes the same Elasticsearch document as the ingest API.

For each collection, for N synthetic granules:
  1. ingest the granule's UMM-G JSON through the ingest API (with its concept id),
     wait for the indexer, read the stored document from Elasticsearch          -> doc A
  2. bulk-load the same granule with perf-load/load!, read the document again   -> doc B
  3. compare _source field by field, plus _version and the index it landed in.
Fields allowed to differ: revision-date*, created-at (the API stamps the wall clock; the bulk
path uses a fixed timestamp). Anything else is reported as a mismatch.

usage: verify_bulk.py [N per collection, default 40] [first index, default 0]
"""
import json, os, re, sys, time, urllib.request, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin"))
import nrepl

HERE = os.path.dirname(os.path.abspath(__file__))
ALLOWED = {"revision-date", "revision-date-doc-values", "revision-date-stored-doc-values",
           "created-at"}
ES = "http://localhost:9210"


def call(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body.encode() if body else None, method=method,
                                 headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def clj(code):
    vals, failed = nrepl.evaluate(code, quiet=True)
    if failed:
        sys.exit("nREPL evaluation failed: " + code)
    return vals[-1] if vals else None


def es_doc(cid):
    q = json.dumps({"query": {"ids": {"values": [cid]}}, "version": True, "size": 1})
    st, body = call("POST", f"{ES}/1_small_collections,1_c*/_search", q,
                    {"Content-Type": "application/json"})
    hits = json.loads(body)["hits"]["hits"]
    return hits[0] if hits else None


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    first = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    keys = [k for k in re.findall(r":key :(\w+)", open(os.path.join(HERE, "collections.edn")).read())
            if k != "warmup"]
    clj(f'(do (remove-ns (quote perf-load)) (remove-ns (quote perf-gen)) (load-file "{HERE}/clj/perf_gen.clj") (load-file "{HERE}/clj/perf_load.clj") '
        f'(reset! perf-load/perf-dir "{HERE}") nil)')
    total = bad = 0
    for k in keys:
        path = os.path.join(HERE, "data", f"verify-{k}.jsonl")
        clj(f'(perf-load/dump-json! :{k} {first} {first + n} "{path}")')
        rows = [json.loads(l) for l in open(path)]
        for r in rows:
            st, body = call("PUT", f"http://localhost:3002/providers/{r['provider-id']}/granules/"
                            + urllib.request.quote(r["native-id"], safe=""), r["metadata"],
                            {"Content-Type": r["format"], "Accept": "application/json",
                             "Authorization": "mock-echo-system-token",
                             "Concept-Id": r["concept-id"]})
            if st not in (200, 201):
                sys.exit(f"API ingest failed {st} {body[:300]}")
        a = {}
        deadline = time.time() + 60
        while len(a) < len(rows) and time.time() < deadline:
            call("POST", f"{ES}/_refresh")
            for r in rows:
                if r["concept-id"] not in a:
                    d = es_doc(r["concept-id"])
                    if d:
                        a[r["concept-id"]] = d
        if len(a) < len(rows):
            sys.exit(f"{k}: only {len(a)} of {len(rows)} API-ingested granules were indexed")
        print(k, clj(f"(perf-load/load! :{k} {first} {first + n})"))
        call("POST", f"{ES}/_refresh")
        diffs = {}
        for r in rows:
            A, B = a[r["concept-id"]], es_doc(r["concept-id"])
            total += 1
            fields = set()
            # proof that B really is the bulk-written document and A was the API-written one
            if not (B["_source"]["revision-date"].startswith("2026-11-17T00:00:00")
                    and A["_source"]["revision-date"] != B["_source"]["revision-date"]):
                fields.add("revision-date (bulk write did not replace the API document)")
            for f in set(A["_source"]) | set(B["_source"]):
                if f not in ALLOWED and A["_source"].get(f) != B["_source"].get(f):
                    fields.add(f)
            for meta in ("_index", "_version"):
                if A[meta] != B[meta]:
                    fields.add(meta)
            if fields:
                bad += 1
                for f in fields:
                    diffs.setdefault(f, (A["_source"].get(f, A.get(f)), B["_source"].get(f, B.get(f))))
        print(f"{k}: compared {len(rows)} documents, {len(A['_source'])} fields each, "
              f"index {A['_index']}; mismatching fields: {sorted(diffs) or 'none'}")
        for f, (x, y) in diffs.items():
            print(f"    {f}: api={json.dumps(x)[:200]}  bulk={json.dumps(y)[:200]}")
    print(f"TOTAL compared {total}, documents with a mismatch {bad}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
