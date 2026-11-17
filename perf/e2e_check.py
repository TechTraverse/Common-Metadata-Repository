#!/usr/bin/env python3
"""End-to-end proof on the local CMR: ingest one real granule through the ingest API and find
it with a spatial search as a guest. Prints each step."""
import json, time, urllib.request, urllib.error


def call(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body.encode() if body else None, method=method,
                                 headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, dict(r.headers), r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


item = json.loads(open("data/real/C2980666614-LAADS.jsonl").readline())
umm = item["umm"]
ver = umm["MetadataSpecification"]["Version"]
pts = umm["SpatialExtent"]["HorizontalSpatialDomain"]["Geometry"]["GPolygons"][0]["Boundary"]["Points"]
print("granule", umm["GranuleUR"], "polygon", [(p["Longitude"], p["Latitude"]) for p in pts])
st, h, b = call("PUT", "http://localhost:3002/providers/LAADS/granules/"
                + urllib.request.quote(umm["GranuleUR"], safe=""), json.dumps(umm),
                {"Content-Type": f"application/vnd.nasa.cmr.umm+json;version={ver}",
                 "Authorization": "mock-echo-system-token", "Accept": "application/json"})
print("ingest:", st, b[:200])
t0 = time.time()
inside = "http://localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS&bounding_box=-175,22,-172,25"
while True:
    st, h, b = call("GET", inside)
    if h.get("CMR-Hits") != "0" or time.time() - t0 > 30:
        break
    time.sleep(0.2)
print(f"spatial search (box inside the tile), guest: status {st}, hits {h.get('CMR-Hits')}, "
      f"CMR-Took {h.get('CMR-Took')} ms, visible {time.time()-t0:.1f} s after ingest returned")
print("  ids:", [e["id"] + " " + e["title"] for e in json.loads(b)["feed"]["entry"]])
st, h, b = call("GET", "http://localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS&bounding_box=10,10,20,20")
print("spatial search (box elsewhere): hits", h.get("CMR-Hits"))
st, h, b = call("GET", "http://localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS&point=-175,25")
print("spatial search (point inside): hits", h.get("CMR-Hits"))
