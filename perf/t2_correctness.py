#!/usr/bin/env python3
"""Task 2 correctness gate. Three checks, run against the loaded indexes.

  column   For a sample of documents in every granule index: the ords-bin value read back from
           the doc-values column (Elasticsearch `docvalue_fields`) decodes to exactly the
           ords-info and ords arrays in the document's _source. Shapes are a pure function of
           those two arrays, so equal arrays mean equal shapes.
  proof    Shows the switch really changes where the script reads from: a hand-written document
           whose _source describes a box in one place and whose ords-bin describes a box
           somewhere else is found at the first place with the switch off and at the second
           with it on. The document is deleted afterwards.
  queries  Every benchmark query, plus polar, antimeridian and multi-shape cases, is run
           through the CMR search API with the switch off and on: hit counts and the ordered
           list of the first 2,000 concept ids must be identical.

usage: t2_correctness.py [column|proof|queries|all] [--sample N per index, default 200000]
"""
import argparse, base64, json, os, struct, sys, urllib.parse, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "bin"))
import nrepl      # noqa: E402
import queries as Q   # noqa: E402

ES = "http://localhost:9210"
SEARCH = "http://localhost:3003"
NS = "cmr.search.data.complex-to-simple-converters.spatial"


def http(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body.encode() if body else None, method=method,
                                 headers={"Content-Type": "application/json"} if headers is None else headers)
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {}, e.read()


def switch(on):
    vals, failed = nrepl.evaluate(f"({NS}/set-spatial-script-use-doc-values! {'true' if on else 'false'})"
                                  f" ({NS}/spatial-script-use-doc-values)", quiet=True)
    assert not failed and vals[-1] == ("true" if on else "false"), vals


def unpack(b64):
    raw = base64.b64decode(b64)
    ints = struct.unpack(f">{len(raw)//4}i", raw)
    n = ints[0]
    return list(ints[1:1 + n]), list(ints[1 + n:])


def check_column(sample):
    _, _, raw = http("GET", ES + "/_cat/indices/1_c*?format=json&h=index")
    total = bad = nobin = 0
    for idx in sorted(x["index"] for x in json.loads(raw)):
        seen, after, shapes, multi = 0, None, set(), 0
        while seen < sample:
            body = {"size": 5000, "sort": ["_doc"], "_source": ["ords-info", "ords", "concept-id"],
                    "docvalue_fields": ["ords-bin"], "query": {"exists": {"field": "concept-id"}}}
            if after:
                body["search_after"] = after
            _, _, raw = http("POST", f"{ES}/{idx}/_search", json.dumps(body))
            hits = json.loads(raw)["hits"]["hits"]
            if not hits:
                break
            for h in hits:
                src = h["_source"]
                col = h.get("fields", {}).get("ords-bin")
                if not col:
                    nobin += 1
                    if src.get("ords"):
                        bad += 1
                    continue
                info, ords = unpack(col[0])
                if info != src.get("ords-info") or ords != src.get("ords"):
                    bad += 1
                    print("MISMATCH", idx, src.get("concept-id"))
                shapes.add(tuple(info))
                multi += len(info) > 2
            seen += len(hits)
            after = hits[-1]["sort"]
        total += seen
        print(f"{idx}: {seen:,} documents compared; shape-type/length signatures {sorted(shapes)[:6]}; "
              f"documents with more than one shape {multi:,}")
    print(f"column check: {total:,} documents, {bad} mismatches, {nobin} without an ords-bin value")
    return bad == 0


def check_proof():
    idx = "1_c1000000099_lpcloud"
    def box(w, s, e, n):   # bounding rectangle: type 3, 4 ordinates (west, north, east, south)
        return [3, 4], [int(v * 1e7) for v in (w, n, e, s)]
    info_a, ords_a = box(10, 10, 20, 20)       # what _source says
    info_b, ords_b = box(-100, -40, -90, -30)  # what the column says
    packed = struct.pack(f">{1 + len(info_b) + len(ords_b)}i", len(info_b), *info_b, *ords_b)
    _, _, raw = http("POST", f"{ES}/{idx}/_search", json.dumps({"size": 1, "query": {"exists": {"field": "ords-bin"}}}))
    doc = json.loads(raw)["hits"]["hits"][0]["_source"]
    doc.update({"concept-id": "G1-PROOF", "granule-ur": "proof", "granule-ur-lowercase": "proof", "ords-info": info_a, "ords": ords_a,
                "ords-bin": base64.b64encode(packed).decode(),
                # rectangles that pass the pre-filter everywhere and never satisfy the LR shortcut
                "mbr-west": -180, "mbr-east": 180, "mbr-north": 90, "mbr-south": -90,
                "mbr-west-doc-values": -180, "mbr-east-doc-values": 180,
                "mbr-north-doc-values": 90, "mbr-south-doc-values": -90,
                "mbr-crosses-antimeridian": False})
    for k in [k for k in doc if k.startswith("lr-")]:
        del doc[k]
    http("PUT", f"{ES}/{idx}/_doc/G1-PROOF?refresh=true", json.dumps(doc))
    ok = True
    try:
        for name, bbox in (("where _source says", "12,12,18,18"), ("where ords-bin says", "-98,-38,-92,-32")):
            for on in (False, True):
                switch(on)
                _, h, raw = http("GET", f"{SEARCH}/granules.json?collection_concept_id={Q.WARMUP_CID}"
                                 f"&bounding_box={bbox}&granule_ur=proof&page_size=5", headers={})
                found = h.get("cmr-hits") == "1"
                expect = (name.startswith("where _source")) != on
                ok &= found == expect
                print(f"proof: box {name}, switch {'on ' if on else 'off'}: found={found} expected={expect}")
    finally:
        switch(False)
        http("DELETE", f"{ES}/{idx}/_doc/G1-PROOF?refresh=true")
    return ok


EXTRA = [("polar-north", "bounding_box", "-180,80,180,90"), ("polar-south", "bounding_box", "-180,-90,180,-80"),
         ("pole-point", "point", "0,90"), ("antimeridian-box", "bounding_box", "170,-10,-170,10"),
         ("antimeridian-poly", "polygon", "175,-5,-175,-5,-175,5,175,5,175,-5"),
         ("antimeridian-point", "point", "180,0"), ("line", "line", "-170,-60,170,60"),
         ("circle", "circle", "10,50,200000"), ("world", "bounding_box", "-180,-90,180,90")]


def ids(params):
    url = SEARCH + "/granules.json?" + urllib.parse.urlencode(params, safe="[],:")
    st, h, raw = http("GET", url, headers={})
    if st != 200:
        return st, raw[:200]
    return int(h["cmr-hits"]), [e["id"] for e in json.loads(raw)["feed"]["entry"]]


def check_queries():
    cases = []
    for q in Q.queries():
        if q["page_size"] == 10:
            cases.append((q["id"].rsplit(".", 1)[0], [p for p in q["params"] if p[0] != "page_size"]))
    for k, c in Q.COLLECTIONS.items():
        for name, param, val in EXTRA:
            cases.append((f"{k}.{name}", [("collection_concept_id", c["cid"]), (param, val)]))
        cases.append((f"{k}.two-shapes-or", [("collection_concept_id", c["cid"]), ("bounding_box[]", c["box1"]),
                                             ("point", c["point"]), ("options[spatial][or]", "true")]))
    # provider-wide (several indexes at once) and reverse sort
    cases.append(("provider-LPCLOUD.bigbox", [("provider", "LPCLOUD"), ("bounding_box", "-10,35,30,65")]))
    cases.append(("mod09ga.bigbox.sort-desc", [("collection_concept_id", "C2202497474-LPCLOUD"),
                                               ("bounding_box", "-10,35,30,65"), ("sort_key", "-start_date")]))
    bad = nonzero = 0
    for name, params in cases:
        params = params + [("page_size", "2000")]
        switch(False); off = ids(params)
        switch(True); on = ids(params)
        same = off == on
        bad += not same
        nonzero += isinstance(off[0], int) and off[0] > 0 and len(off[1]) > 0
        print(f"{'ok  ' if same else 'DIFF'} {name:34s} hits off={off[0]} on={on[0]} ids compared={len(off[1]) if isinstance(off[1], list) else off[1]}")
    switch(False)
    print(f"query check: {len(cases)} queries, {nonzero} with hits, {bad} differing")
    return bad == 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", nargs="?", default="all")
    ap.add_argument("--sample", type=int, default=200000)
    a = ap.parse_args()
    ok = True
    if a.what in ("column", "all"):
        ok &= check_column(a.sample)
    if a.what in ("proof", "all"):
        ok &= check_proof()
    if a.what in ("queries", "all"):
        ok &= check_queries()
    print("GATE", "PASSED" if ok else "FAILED")
    sys.exit(0 if ok else 1)
