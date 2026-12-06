#!/usr/bin/env python3
"""Task 4: what a shorter refresh costs under heavy writes. For each setting, re-index the 3,000
saved granules ROUNDS times through the batch path (t4-check/drain, 64 threads) while a search
probe runs, and record Elasticsearch refresh/merge/segment counters before and after.
Needs `laads` defined in the JVM (see t4_check.clj). Appends to results/t4-refresh-cost.jsonl."""
import json, os, statistics, sys, threading, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "bin"))
import nrepl  # noqa: E402
IDX = "http://localhost:9210/1_c2980666614_laads"
Q = {"box": "http://localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS&bounding_box=-80,-25,-40,5&page_size=10",
     "plain": "http://localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS&page_size=10"}
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5

def get(url, data=None, method="GET"):
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.headers, r.read()

def stats():
    t = json.loads(get(IDX + "/_stats/refresh,merge,segments,indexing")[1])["_all"]["primaries"]
    return dict(refreshes=t["refresh"]["total"], refresh_ms=t["refresh"]["total_time_in_millis"],
                merges=t["merges"]["total"], merge_ms=t["merges"]["total_time_in_millis"],
                segments=t["segments"]["count"], indexed=t["indexing"]["index_total"],
                index_ms=t["indexing"]["index_time_in_millis"])

def probe(tooks, stop):
    while not stop.is_set():
        for k, u in Q.items():
            try:
                tooks[k].append(int(get(u)[0]["CMR-Took"]))
            except Exception:
                tooks[k].append(-1)
        stop.wait(0.25)

pc = lambda v, p: sorted(v)[max(0, int(len(v) * p / 100 + 0.999) - 1)] if v else None
for name, interval, bulk_refresh, write in (("idle-1s", "1s", "false", False), ("1s", "1s", "false", True),
                                            ("200ms", "200ms", "false", True), ("100ms", "100ms", "false", True),
                                            ("1s+refresh-per-batch", "1s", "true", True), ("1s-again", "1s", "false", True)):
    get(IDX + "/_settings", json.dumps({"index": {"refresh_interval": interval}}).encode(), "PUT")
    nrepl.evaluate("(do (cmr.indexer.config/set-indexer-batch-linger-ms! 0) (cmr.indexer.config/set-indexer-batch-refresh! %s))" % bulk_refresh, quiet=True)
    time.sleep(3)
    tooks, stop = {k: [] for k in Q}, threading.Event()
    before, t0 = stats(), time.time()
    th = threading.Thread(target=probe, args=(tooks, stop)); th.start()
    if write:
        vals, failed = nrepl.evaluate("(vec (for [_ (range %d)] (select-keys (t4-check/drain :batch 64 laads) [:per-s :errors :batches])))" % ROUNDS, quiet=True)
    else:
        vals, failed = ["idle"], False
        time.sleep(12)
    secs = time.time() - t0
    stop.set(); th.join()
    after = stats()
    rec = dict(setting=name, interval=interval, bulk_refresh=bulk_refresh, seconds=round(secs, 1), drains=str(vals[-1]) if vals else None,
               failed=bool(failed), delta={k: after[k] - before[k] for k in before if k != "segments"},
               segments_before=before["segments"], segments_after=after["segments"],
               search={k: dict(n=len(v), p50=statistics.median(v), p95=pc(v, 95), max=max(v)) for k, v in tooks.items()})
    with open(os.path.join(HERE, "results", "t4-refresh-cost.jsonl"), "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec))
get(IDX + "/_settings", json.dumps({"index": {"refresh_interval": "1s"}}).encode(), "PUT")
nrepl.evaluate("(cmr.indexer.config/set-indexer-batch-refresh! false)", quiet=True)
