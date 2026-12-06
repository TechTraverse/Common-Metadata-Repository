#!/usr/bin/env python3
"""Task 4 gate G2: a granule's life through the real APIs, batch switch off and on.
ingest, update, delete, re-ingest; after each step record search hits and the Elasticsearch
document version. The two sequences must be equal. usage: t4_lifecycle.py ROW_OFF ROW_ON"""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "bin"))
import nrepl  # noqa: E402
CID, IDX = "C2980666614-LAADS", "1_c2980666614_laads"
H = {"Accept": "application/json", "Authorization": "mock-echo-system-token"}

def call(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body.encode() if body else None, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, dict((k.lower(), v) for k, v in r.headers.items()), r.read()
    except urllib.error.HTTPError as e:
        return e.code, {}, e.read()

def state(native, concept):
    time.sleep(2.5)
    _, h, _ = call("GET", "http://localhost:3003/granules.json?page_size=1&collection_concept_id=%s&granule_ur=%s"
                   % (CID, urllib.parse.quote(native, safe="")))
    st, _, b = call("GET", "http://localhost:9210/%s/_doc/%s?_source=false" % (IDX, concept))
    d = json.loads(b)
    return {"hits": int(h.get("cmr-hits", -1)), "es_found": d.get("found"), "es_version": d.get("_version")}

def life(row):
    url = "http://localhost:3002/providers/%s/granules/%s" % (row["provider-id"], urllib.parse.quote(row["native-id"], safe=""))
    put = lambda: call("PUT", url, row["metadata"], dict(H, **{"Content-Type": row["format"]}))
    out = []
    for step, f in (("ingest", put), ("update", put), ("delete", lambda: call("DELETE", url, None, H)), ("re-ingest", put)):
        st, _, b = f()
        j = json.loads(b)
        concept = j["concept-id"]
        out.append(dict(step=step, status=st, revision=j["revision-id"], **state(row["native-id"], concept)))
    return out

rows = [json.loads(l) for l in open(os.path.join(HERE, "data", "ingest-t4-g1-ingest-vnp46a1.jsonl"))]
res = {}
for name, flag, i in (("off", "false", int(sys.argv[1])), ("on", "true", int(sys.argv[2]))):
    nrepl.evaluate("(cmr.indexer.config/set-indexer-batch-granule-updates! %s)" % flag, quiet=True)
    res[name] = life(rows[i])
nrepl.evaluate("(cmr.indexer.config/set-indexer-batch-granule-updates! false)", quiet=True)
for k, v in res.items():
    print(k, json.dumps(v))
strip = lambda seq: [(s["step"], s["hits"], s["es_found"], s["es_version"]) for s in seq]
print("IDENTICAL" if strip(res["off"]) == strip(res["on"]) else "DIFFERENT")
