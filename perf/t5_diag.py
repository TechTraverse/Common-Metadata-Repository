#!/usr/bin/env python3
"""Task 5: is the VNP46A1 cold regression against master a build-to-build layout difference?

Repeat builds of the Task 3a Q4 diagnostic copies of the VNP46A1 granule index, by the same
procedure (Elasticsearch _reindex from the branch index, same shards, mapping, refresh interval,
batch size 2000), so that the spread between builds of identical documents can be compared with
the difference the ords-bin column makes.

  build N [SLICES]   t5_noords_<i> (ords-bin removed from documents and mapping: the documents
                     master's indexer writes) and t5_copy_<i> (as-is), i = 1..N, built in
                     alternation, one at a time. SLICES (default 5) is the number of parallel
                     reindex workers; with another value the names get the suffix _s<SLICES>.
  plan               writes plans/t5-regr.json for every t5_* index that exists (+ the real index)
  delete             deletes every t5_* index
Records sizes and segments in results/t5-diag-indexes.json.
"""
import json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from t3a_diag import http, describe, SRC  # noqa: E402

OUT = os.path.join(HERE, "results", "t5-diag-indexes.json")
CONTROLS = ["vnp46a1.none.all.ps10", "vnp46a1.point.all.ps10", "vnp46a1.bigbox.t30.ps10"]


def existing():
    _, r = http("GET", "/_cat/indices/t5_*?format=json&h=index")
    return sorted(x["index"] for x in r) if isinstance(r, list) else []


def build(n, slices=5):
    _, m = http("GET", f"/{SRC}/_mapping")
    mapping = m[SRC]["mappings"]
    _, s = http("GET", f"/{SRC}/_settings")
    idx = s[SRC]["settings"]["index"]
    settings = {"number_of_shards": idx["number_of_shards"],
                "number_of_replicas": idx["number_of_replicas"],
                "refresh_interval": idx.get("refresh_interval", "1s")}
    noords = {**mapping, "properties": {k: v for k, v in mapping["properties"].items()
                                        if k != "ords-bin"}}
    log = json.load(open(OUT)) if os.path.exists(OUT) else \
        {"source": describe(SRC), "settings": settings, "copies": {}}
    sfx = "" if slices == 5 else f"_s{slices}"
    for i in range(1, n + 1):
        for base, mp, script in (("t5_noords", noords, "ctx._source.remove('ords-bin')"),
                                 ("t5_copy", mapping, None)):
            name = f"{base}{sfx}_{i}"
            if name in log["copies"] and name in existing():
                continue
            http("DELETE", f"/{name}")
            st, r = http("PUT", f"/{name}", {"settings": {"index": settings}, "mappings": mp})
            assert st == 200, r
            body = {"source": {"index": SRC, "size": 2000}, "dest": {"index": name}}
            if script:
                body["script"] = {"source": script, "lang": "painless"}
            t0 = time.time()
            st, r = http("POST", f"/_reindex?slices={slices}&refresh=true&wait_for_completion=true", body)
            assert st == 200 and not r.get("failures"), str(r)[:1000]
            http("POST", f"/{name}/_flush")
            # let background merges finish so the layout is final before it is recorded
            while True:
                _, ms = http("GET", f"/{name}/_stats/merge")
                if ms["_all"]["primaries"]["merges"]["current"] == 0:
                    break
                time.sleep(5)
            http("POST", f"/{name}/_flush")
            d = describe(name)
            d.update(reindex_seconds=round(time.time() - t0), reindexed=r.get("total"),
                     ords_bin_in_mapping="ords-bin" in mp["properties"], script=script, slices=slices)
            log["copies"][name] = d
            json.dump(log, open(OUT, "w"), indent=1)
            print(name, json.dumps({k: d[k] for k in ("granules", "lucene_docs", "store_bytes",
                                                      "segments", "reindex_seconds")}), flush=True)


def plan():
    items = [dict(id=q, mode="direct", index=ix, states=["cold"], samples=2, attribute=True)
             for ix in existing() + [SRC] for q in CONTROLS]
    p = os.path.join(HERE, "plans", "t5-regr.json")
    json.dump({"switch": "off", "captured": ["t3a-requests-off.json"], "items": items},
              open(p, "w"), indent=1)
    print(p, len(items), "items")


if __name__ == "__main__":
    {"build": lambda: build(int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 5),
     "plan": plan,
     # by name: the cluster refuses wildcard deletes (action.destructive_requires_name)
     "delete": lambda: [print(n, http("DELETE", f"/{n}")) for n in existing()]}[sys.argv[1]]()
