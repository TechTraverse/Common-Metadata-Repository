"""Step 0: fetch collection metadata (UMM-C JSON) for the candidate collections and print
what is needed to plan the granule harvest. ~6 requests."""
import json, os, sys
import polite

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "harvest")
polite.LOG = os.path.join(OUT, "requests.jsonl")

IDS = sys.argv[1:]
for cid in IDS:
    st, rh, body = polite.get(f"/search/collections.umm_json?concept_id={cid}", tag="collection")
    d = json.loads(body)
    if st != 200 or not d.get("items"):
        print(cid, "status", st, "no items")
        continue
    it = d["items"][0]
    with open(os.path.join(OUT, f"{cid}.collection.json"), "w") as f:
        json.dump(it, f)
    u, m = it["umm"], it["meta"]
    se = u.get("SpatialExtent", {})
    print(cid, u.get("ShortName"), u.get("Version"), "| fmt", m.get("format"),
          "| gsr", se.get("GranuleSpatialRepresentation"),
          "| orbit", bool(se.get("OrbitParameters")),
          "| temporal", json.dumps(u.get("TemporalExtents"))[:200],
          "| umm version", u.get("MetadataSpecification", {}).get("Version"))
    st, rh, body = polite.get(f"/search/granules.json?collection_concept_id={cid}&page_size=0", tag="count")
    print("   granules:", rh.get("cmr-hits"), "took", rh.get("cmr-took"))
print("requests so far:", polite.nreq())
