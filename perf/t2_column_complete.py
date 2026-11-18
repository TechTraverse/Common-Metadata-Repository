#!/usr/bin/env python3
"""Correction to the Task 2 column check (t2_correctness.py column).

That check paged each index with sort ["_doc"] + search_after across all 5 shards. _doc is a
per-shard document number, so at every page boundary documents in other shards whose number
equals the last hit's were skipped, so some granules were never compared.

This version walks each shard separately (preference=_shards:N, where _doc is unique), checks
every granule (ords-bin decodes to _source's ords-info and ords), and compares the number
checked with the index's granule count. It also lists, per index, how many granules the old
paging would have skipped, by re-running the old paging and diffing the concept ids.
usage: t2_column_complete.py [INDEX ...]   (default: every 1_c* granule index)
"""
import base64, json, struct, sys, urllib.request

ES = "http://localhost:9210"


def post(path, body):
    req = urllib.request.Request(ES + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())


def get(path):
    with urllib.request.urlopen(ES + path, timeout=600) as r:
        return json.loads(r.read())


def unpack(b64):
    raw = base64.b64decode(b64)
    ints = struct.unpack(f">{len(raw)//4}i", raw)
    n = ints[0]
    return list(ints[1:1 + n]), list(ints[1 + n:])


def walk(idx, preference=None):
    """Yields hits, paging by _doc (per shard if preference is given)."""
    after = None
    path = f"/{idx}/_search" + (f"?preference={preference}" if preference else "")
    while True:
        body = {"size": 5000, "sort": ["_doc"], "_source": ["ords-info", "ords", "concept-id"],
                "docvalue_fields": ["ords-bin"], "query": {"exists": {"field": "concept-id"}}}
        if after:
            body["search_after"] = after
        hits = post(path, body)["hits"]["hits"]
        if not hits:
            return
        yield from hits
        after = hits[-1]["sort"]


def main():
    idxs = sys.argv[1:] or sorted(x["index"] for x in get("/_cat/indices/1_c*?format=json&h=index"))
    grand = dict(granules=0, checked=0, bad=0, nobin=0, old_skipped=0)
    for idx in idxs:
        shards = int(get(f"/{idx}/_settings")[idx]["settings"]["index"]["number_of_shards"])
        count = post(f"/{idx}/_count", {"query": {"exists": {"field": "concept-id"}}})["count"]
        seen, bad, nobin = set(), 0, 0
        for s in range(shards):
            for h in walk(idx, f"_shards:{s}"):
                cid = h["_source"].get("concept-id")
                seen.add(cid)
                col = h.get("fields", {}).get("ords-bin")
                src = h["_source"]
                if not col:
                    nobin += 1
                    bad += bool(src.get("ords"))
                    continue
                info, ords = unpack(col[0])
                if info != src.get("ords-info") or ords != src.get("ords"):
                    bad += 1
                    print("MISMATCH", idx, cid, flush=True)
        old = {h["_source"].get("concept-id") for h in walk(idx)}
        skipped = seen - old
        print(f"{idx}: granules {count:,}; checked {len(seen):,}; mismatches {bad}; "
              f"without ords-bin {nobin}; old paging covered {len(old):,}, skipped {len(skipped):,}"
              f"{' (examples ' + ', '.join(sorted(skipped)[:3]) + ')' if skipped else ''}", flush=True)
        for k, v in dict(granules=count, checked=len(seen), bad=bad, nobin=nobin,
                         old_skipped=len(skipped)).items():
            grand[k] += v
    print("complete column check:", json.dumps(grand), "PASSED" if grand["bad"] == 0
          and grand["checked"] == grand["granules"] else "FAILED", flush=True)


if __name__ == "__main__":
    main()
