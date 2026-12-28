#!/usr/bin/env python3
"""Task 7: segment layout and preload, measurement only. No CMR source change; settings on
diagnostic copies only.

Copies are built from the branch indexes with Elasticsearch _reindex by the Task 5 procedure
(same shards, replicas, mapping, refresh interval; batch 2000; 5 slices), one at a time.

  build COLL VARIANT I     creates t7_<COLL>_<VARIANT>_<I>
        COLL     vnp (VNP46A1), mod (MOD09GA), warm (the 50,000-granule warm-up index; pilot only)
        VARIANT  def    default settings
                 floor  index.merge.policy.floor_segment = 250mb (the merge policy treats every
                        segment below 250 MB as equal and keeps merging them: a few large
                        segments per shard, maintained while writes continue)
                 m1     default settings, then force-merged to one segment per shard
                 ncf    index.compound_format = false, then force-merged to one segment per
                        shard. Elasticsearch writes flushed segments as compound files whatever
                        the setting; only merged segments follow it. So the merge is what gives
                        one file per Lucene file type, which index.store.preload needs to
                        select by extension.
  plan NAME INDEX...       writes plans/t7-NAME.json: the captured requests (switch on) of the
                           index's collection, sent directly, cold, with byte attribution
  run --dir D --label L --plan P [--reset stopped]
        t3a.py's runner with its results directory set to results/D (so layouts are extracted
        afresh and nothing from earlier tasks is overwritten).
        --reset stopped: instead of restart-then-drop-caches, stop the container, drop the VM
        page cache, start it, and record time to ready and the resident bytes of the target
        index (needed for preload, which loads at shard open).
  preload INDEX EXT...     close, set index.store.preload, open (EXT none = remove)
  describe INDEX STAGE     appends sizes and segments to results/t7/indexes.jsonl
  delete INDEX...
"""
import argparse, json, os, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "bin"))
from t3a_diag import http, describe  # noqa: E402

SRC = {"vnp": "1_c2980666614_laads", "mod": "1_c2202497474_lpcloud", "warm": "1_c1000000099_lpcloud"}
QUERIES = {"vnp": ["vnp46a1.bigbox.all.ps10", "vnp46a1.bigbox.t30.ps10", "vnp46a1.none.all.ps10"],
           "mod": ["mod09ga.bigbox.all.ps10", "mod09ga.point.all.ps10"],
           "warm": ["mod09ga.bigbox.all.ps10"]}
VARIANTS = {"def": {}, "floor": {"merge.policy.floor_segment": "250mb"}, "m1": {},
            "ncf": {"compound_format": "false"}}
OUT = os.path.join(HERE, "results", "t7")
os.makedirs(OUT, exist_ok=True)


def coll_of(index):
    for k, v in SRC.items():
        if index == v or index.startswith(f"t7_{k}_"):
            return k
    raise ValueError(index)


def wait_merges(name):
    while True:
        _, ms = http("GET", f"/{name}/_stats/merge")
        if ms["_all"]["primaries"]["merges"]["current"] == 0:
            return
        time.sleep(5)


def record(name, stage, **extra):
    time.sleep(12)   # store size statistics are cached for 10 s
    d = describe(name)
    _, ms = http("GET", f"/{name}/_stats/merge,refresh,indexing")
    p = ms["_all"]["primaries"]
    _, st = http("GET", f"/{name}/_settings?flat_settings=true")
    d.update(stage=stage, ts=time.strftime("%Y-%m-%dT%H:%M:%S"),
             merges=p["merges"]["total"], merge_ms=p["merges"]["total_time_in_millis"],
             refreshes=p["refresh"]["total"], indexed=p["indexing"]["index_total"],
             settings={k: v for k, v in st[name]["settings"].items()
                       if k.split(".")[1] in ("merge", "compound_format", "store", "refresh_interval")},
             **extra)
    with open(os.path.join(OUT, "indexes.jsonl"), "a") as f:
        f.write(json.dumps(d) + "\n")
    print(name, stage, json.dumps({k: d[k] for k in ("granules", "lucene_docs", "store_bytes",
                                                     "segments", "segments_per_shard")}), flush=True)
    return d


def build(coll, variant, i):
    src, name = SRC[coll], f"t7_{coll}_{variant}_{i}"
    _, m = http("GET", f"/{src}/_mapping")
    _, s = http("GET", f"/{src}/_settings")
    idx = s[src]["settings"]["index"]
    settings = {"number_of_shards": idx["number_of_shards"],
                "number_of_replicas": idx["number_of_replicas"],
                "refresh_interval": idx.get("refresh_interval", "1s"), **VARIANTS[variant]}
    http("DELETE", f"/{name}")
    st, r = http("PUT", f"/{name}", {"settings": {"index": settings}, "mappings": m[src]["mappings"]})
    assert st == 200, r
    t0 = time.time()
    st, r = http("POST", "/_reindex?slices=5&refresh=true&wait_for_completion=true",
                 {"source": {"index": src, "size": 2000}, "dest": {"index": name}})
    assert st == 200 and not r.get("failures"), str(r)[:1000]
    http("POST", f"/{name}/_flush")
    wait_merges(name)
    http("POST", f"/{name}/_flush")
    secs, fm = round(time.time() - t0), None
    if variant in ("m1", "ncf"):
        record(name, "before-forcemerge", reindex_seconds=secs)
        t1 = time.time()
        st, r2 = http("POST", f"/{name}/_forcemerge?max_num_segments=1")
        assert st == 200, r2
        http("POST", f"/{name}/_flush")
        fm = round(time.time() - t1)
    d = record(name, "built", reindex_seconds=secs, forcemerge_seconds=fm, reindexed=r.get("total"),
               variant=variant, source=src)
    _, c = http("GET", f"/{src}/_count")
    assert d["granules"] == c["count"], (d["granules"], c["count"])


def plan(name, indexes, samples):
    items = [dict(id=q, mode="direct", index=ix, states=["cold"], samples=samples, attribute=True)
             for ix in indexes for q in QUERIES[coll_of(ix)]]
    p = os.path.join(HERE, "plans", f"t7-{name}.json")
    json.dump({"switch": "on", "captured": ["t3a-requests-on.json"], "items": items}, open(p, "w"), indent=1)
    print(p, len(items), "items")


def run(a):
    import bench, t3a, t3a_attr as A
    d = os.path.join(HERE, "results", a.dir)
    os.makedirs(d, exist_ok=True)
    cap = os.path.join(d, "t3a-requests-on.json")
    if not os.path.exists(cap):
        shutil.copy(os.path.join(HERE, "results", "t3a-requests-on.json"), cap)
    t3a.RESULTS = d
    if a.reset == "stopped":
        targets = sorted({i["index"] for i in json.load(open(a.plan))["items"]})

        def reset():
            subprocess.run(["docker", "stop", bench.ES_CONTAINER], check=True, capture_output=True)
            subprocess.run(["docker", "run", "--rm", "--privileged", "alpine", "sh", "-c",
                            "sync; echo 3 > /proc/sys/vm/drop_caches"], check=True, capture_output=True)
            io_before = None
            t0 = time.time()
            subprocess.run(["docker", "start", bench.ES_CONTAINER], check=True, capture_output=True)
            bench.wait_es()
            ready = time.time() - t0
            io = bench.io_stat()
            res = {}
            with tempfile.TemporaryDirectory() as td:
                for ix in targets:
                    t3a.resident(os.path.join(td, "r"), [ix])
                    rr = A.read_resident(os.path.join(td, "r"))
                    by_ext = {}
                    for f, (_, runs) in rr.items():
                        e = f.rsplit(".", 1)[-1]
                        by_ext[e] = by_ext.get(e, 0) + sum(b - x + 1 for x, b in runs) * 4096
                    res[ix] = dict(resident_bytes=sum(by_ext.values()),
                                   by_ext={k: v for k, v in sorted(by_ext.items()) if v})
            took = []
            for rnd in range(bench.WARMUP_ROUNDS):
                took.append(sum(bench.search(p, f"perf-warmup-{rnd}-{i}")["cmr_took"]
                                for i, p in enumerate(bench.Q.warmup_queries())))
            with open(os.path.join(d, a.label + ".resets.jsonl"), "a") as f:
                f.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), ready_s=round(ready, 1),
                                        start_read_ops=io[0], start_read_bytes=io[1],
                                        resident=res, warmup=took)) + "\n")
            return took
        bench.cold_reset = reset
    t3a.cmd_run(argparse.Namespace(label=a.label, plan=a.plan))


def preload(index, exts):
    for step, (m, p, b) in enumerate((("POST", f"/{index}/_close", None),
                                      ("PUT", f"/{index}/_settings",
                                       {"index.store.preload": exts or None}),
                                      ("POST", f"/{index}/_open", None))):
        st, r = http(m, p, b)
        assert st == 200, (step, r)
    http("GET", f"/_cluster/health/{index}?wait_for_status=yellow&timeout=600s")
    _, s = http("GET", f"/{index}/_settings?flat_settings=true")
    print(index, "preload =", s[index]["settings"].get("index.store.preload"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("coll"); b.add_argument("variant"); b.add_argument("i")
    p = sub.add_parser("plan"); p.add_argument("name"); p.add_argument("indexes", nargs="+")
    p.add_argument("--samples", type=int, default=2)
    r = sub.add_parser("run"); r.add_argument("--dir", required=True); r.add_argument("--label", required=True)
    r.add_argument("--plan", required=True); r.add_argument("--reset", default="restart")
    pl = sub.add_parser("preload"); pl.add_argument("index"); pl.add_argument("exts", nargs="*")
    ds = sub.add_parser("describe"); ds.add_argument("index"); ds.add_argument("stage")
    dl = sub.add_parser("delete"); dl.add_argument("indexes", nargs="+")
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.coll, a.variant, a.i)
    elif a.cmd == "plan":
        plan(a.name, a.indexes, a.samples)
    elif a.cmd == "run":
        run(a)
    elif a.cmd == "preload":
        preload(a.index, a.exts)
    elif a.cmd == "describe":
        record(a.index, a.stage)
    elif a.cmd == "delete":
        for n in a.indexes:
            assert n.startswith("t7_"), n
            print(n, http("DELETE", f"/{n}"))
