#!/usr/bin/env python3
"""Task 3a Q4: diagnostic copies of the VNP46A1 granule index (no CMR change).

  build     creates and fills, from the branch index 1_c2980666614_laads, by the same procedure
            (Elasticsearch _reindex, 5 slices, same shard count, mapping and refresh interval):
              t3a_diag_copy     as-is (controls for the reindex itself and its segment layout)
              t3a_diag_noords   ords-bin removed from the documents and the mapping
                                (the documents master's indexer writes)
              t3a_diag_excl     ords-bin kept as a doc-values column, excluded from _source
            then flushes, and records docs, sizes and segment counts in results/t3a-diag-indexes.json
  build-merged N   builds the same three copies again under the names <copy>_m<N> and
            force-merges each to N segments per shard (equal layout; with _source excludes the
            merge also drops the _recovery_source Elasticsearch keeps after a reindex)
  delete    deletes every t3a_diag_* index
"""
import copy, json, sys, time, urllib.request, urllib.error

ES = "http://localhost:9210"
SRC = "1_c2980666614_laads"
COPIES = ["t3a_diag_copy", "t3a_diag_noords", "t3a_diag_excl"]
OUT = __file__.rsplit("/", 1)[0] + "/results/t3a-diag-indexes.json"


def http(method, path, body=None, timeout=7200):
    req = urllib.request.Request(ES + path, data=json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def describe(index):
    _, segs = http("GET", f"/_cat/segments/{index}?format=json&bytes=b")
    _, st = http("GET", f"/{index}/_stats/store,docs")
    _, cnt = http("GET", f"/{index}/_count")
    per_shard = {}
    for s in segs:
        per_shard[s["shard"]] = per_shard.get(s["shard"], 0) + 1
    return dict(index=index, granules=cnt["count"],
                lucene_docs=st["_all"]["primaries"]["docs"]["count"],
                store_bytes=st["_all"]["primaries"]["store"]["size_in_bytes"],
                segments=len(segs), segments_per_shard=per_shard,
                segment_sizes=sorted((int(s["size"]) for s in segs), reverse=True))


def build(suffix="", merge_to=None):
    _, m = http("GET", f"/{SRC}/_mapping")
    mapping = m[SRC]["mappings"]
    _, s = http("GET", f"/{SRC}/_settings")
    idx = s[SRC]["settings"]["index"]
    settings = {"number_of_shards": idx["number_of_shards"],
                "number_of_replicas": idx["number_of_replicas"],
                "refresh_interval": idx.get("refresh_interval", "1s")}
    variants = {
        "t3a_diag_copy": (mapping, None),
        "t3a_diag_noords": ({**mapping, "properties": {k: v for k, v in mapping["properties"].items()
                                                       if k != "ords-bin"}},
                            "ctx._source.remove('ords-bin')"),
        "t3a_diag_excl": ({**copy.deepcopy(mapping), "_source": {"excludes": ["ords-bin"]}}, None),
    }
    log = json.load(open(OUT)) if suffix and __import__("os").path.exists(OUT) else \
        {"source": describe(SRC), "settings": settings, "copies": {}}
    for base, (mp, script) in variants.items():
        name = base + suffix
        http("DELETE", f"/{name}")
        st, r = http("PUT", f"/{name}", {"settings": {"index": settings}, "mappings": mp})
        assert st == 200, r
        body = {"source": {"index": SRC, "size": 2000}, "dest": {"index": name}}
        if script:
            body["script"] = {"source": script, "lang": "painless"}
        t0 = time.time()
        st, r = http("POST", "/_reindex?slices=5&refresh=true&wait_for_completion=true", body)
        assert st == 200 and not r.get("failures"), str(r)[:1000]
        http("POST", f"/{name}/_flush")
        if merge_to:
            st, r = http("POST", f"/{name}/_forcemerge?max_num_segments={merge_to}")
            assert st == 200, r
        d = describe(name)
        d.update(reindex_seconds=round(time.time() - t0), reindexed=r.get("total"),
                 ords_bin_in_mapping="ords-bin" in mp["properties"],
                 source_excludes=mp.get("_source", {}).get("excludes", []), script=script,
                 force_merged_to=merge_to)
        log["copies"][name] = d
        print(name, json.dumps({k: d[k] for k in ("granules", "lucene_docs", "store_bytes", "segments",
                                                  "reindex_seconds")}), flush=True)
    json.dump(log, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    {"build": lambda: build(),
     "build-merged": lambda: build(f"_m{sys.argv[2]}", int(sys.argv[2])),
     # by name: the cluster refuses wildcard deletes (action.destructive_requires_name)
     "delete": lambda: [print(n, http("DELETE", f"/{n}")) for n in
                        [c + s for c in COPIES for s in ("", "_m1")]]}[sys.argv[1]]()
