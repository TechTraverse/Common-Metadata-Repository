"""Harvest real granule metadata (UMM-G JSON) from production CMR for one collection.

Sampling: K time windows spread over the collection's temporal range (stratified: the range is
cut into K equal slices and one random instant is drawn in each, fixed seed), and for each
window one page of S granules sorted by start_date beginning at that instant. Only
collection + temporal filters are used (the cheap query shapes in production); no spatial
queries are sent to production.

usage: harvest_granules.py <concept-id> <start-iso> <end-iso> <K> <S>
"""
import json, os, random, sys
from datetime import datetime, timedelta, timezone
import polite

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "harvest")
polite.LOG = os.path.join(OUT, "requests.jsonl")

cid, start, end, K, S = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
t0 = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
t1 = datetime.fromisoformat(end).replace(tzinfo=timezone.utc)
rnd = random.Random(20261117)
out_path = os.path.join(OUT, f"{cid}.granules.jsonl")
seen = set()
if os.path.exists(out_path):
    with open(out_path) as f:
        for line in f:
            seen.add(json.loads(line)["meta"]["concept-id"])
n_new = 0
with open(out_path, "a") as out:
    for k in range(K):
        lo = t0 + (t1 - t0) * (k / K)
        inst = lo + (t1 - t0) / K * rnd.random()
        ts = inst.strftime("%Y-%m-%dT%H:%M:%SZ")
        path = (f"/search/granules.umm_json?collection_concept_id={cid}"
                f"&temporal[]={ts},&sort_key=start_date&page_size={S}")
        st, rh, body = polite.get(path, tag=f"granules:{cid}")
        if st != 200:
            print("status", st, body[:300], file=sys.stderr)
            continue
        items = json.loads(body).get("items", [])
        for it in items:
            g = it["meta"]["concept-id"]
            if g in seen:
                continue
            seen.add(g)
            out.write(json.dumps(it, separators=(",", ":")) + "\n")
            n_new += 1
        print(f"{cid} window {k+1}/{K} from {ts}: {len(items)} items, took {rh.get('cmr-took')} ms, "
              f"total distinct {len(seen)}", flush=True)
print(f"done {cid}: {n_new} new, {len(seen)} distinct; requests so far {polite.nreq()}")
