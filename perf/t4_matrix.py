#!/usr/bin/env python3
"""Task 4 measurement: one ingest-to-searchable run under a named configuration, with
Elasticsearch refresh/merge/segment counters before and after and a search probe running
alongside. Appends one line to results/t4-matrix.jsonl.
usage: t4_matrix.py NAME --batch on|off --skip on|off --linger MS --bulk-refresh on|off
                    --interval 1s --rate R --n N --offset O [--poll S]"""
import argparse, json, os, re, statistics, subprocess, sys, threading, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "bin"))
import nrepl  # noqa: E402
IDX = "http://localhost:9210/1_c2980666614_laads"
BOX = ("http://localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS"
       "&bounding_box=-80,-25,-40,5&page_size=10")
PLAIN = "http://localhost:3003/granules.json?collection_concept_id=C2980666614-LAADS&page_size=10"

def get(url, data=None, method="GET"):
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.headers, r.read()

def stats():
    t = json.loads(get(IDX + "/_stats/refresh,merge,segments,indexing")[1])["_all"]["primaries"]
    return dict(refreshes=t["refresh"]["total"], refresh_ms=t["refresh"]["total_time_in_millis"],
                merges=t["merges"]["total"], merge_ms=t["merges"]["total_time_in_millis"],
                segments=t["segments"]["count"], indexed=t["indexing"]["index_total"])

ap = argparse.ArgumentParser()
ap.add_argument("name")
for k, d in (("batch", "off"), ("skip", "off"), ("bulk-refresh", "off"), ("interval", "1s")):
    ap.add_argument("--" + k, default=d)
ap.add_argument("--linger", type=int, default=0)
ap.add_argument("--rate", type=float, default=5)
ap.add_argument("--n", type=int, default=300)
ap.add_argument("--offset", type=int, required=True)
ap.add_argument("--poll", type=float, default=0.05)
ap.add_argument("--sample-every", type=int, default=1)
a = ap.parse_args()
b = lambda v: "true" if v == "on" else "false"
nrepl.evaluate("(do (cmr.indexer.config/set-indexer-batch-granule-updates! %s)"
               " (cmr.indexer.config/set-indexer-skip-granule-association-lookup! %s)"
               " (cmr.indexer.config/set-indexer-batch-refresh! %s)"
               " (cmr.indexer.config/set-indexer-batch-linger-ms! %d))"
               % (b(a.batch), b(a.skip), b(a.bulk_refresh), a.linger), quiet=True)
get(IDX + "/_settings", json.dumps({"index": {"refresh_interval": a.interval}}).encode(), "PUT")
time.sleep(2)
tooks, stop = {"box": [], "plain": []}, threading.Event()
def probe():
    while not stop.is_set():
        for k, u in (("box", BOX), ("plain", PLAIN)):
            try:
                tooks[k].append(int(get(u)[0]["CMR-Took"]))
            except Exception:
                tooks[k].append(-1)
        stop.wait(0.5)
before = stats()
th = threading.Thread(target=probe); th.start()
out = subprocess.run([sys.executable, os.path.join(HERE, "ingest_latency.py"), "--label", "t4-m-" + a.name,
                      "--n", str(a.n), "--rate", str(a.rate), "--offset", str(a.offset), "--poll", str(a.poll), "--sample-every", str(a.sample_every)],
                     capture_output=True, text=True).stdout
stop.set(); th.join()
after = stats()
get(IDX + "/_settings", json.dumps({"index": {"refresh_interval": "1s"}}).encode(), "PUT")
nrepl.evaluate("(do (cmr.indexer.config/set-indexer-batch-granule-updates! false)"
               " (cmr.indexer.config/set-indexer-skip-granule-association-lookup! false)"
               " (cmr.indexer.config/set-indexer-batch-refresh! false))", quiet=True)
m = re.search(r"searchable ms: p50 ([\d.]+) p95 ([\d.]+) max ([\d.]+)", out)
acc = re.search(r"accepted (\d+); became searchable (\d+)", out)
pc = lambda v, p: sorted(v)[max(0, int(len(v) * p / 100 + 0.999) - 1)] if v else None
rec = dict(name=a.name, batch=a.batch, skip=a.skip, linger=a.linger, bulk_refresh=a.bulk_refresh,
           interval=a.interval, rate=a.rate, n=a.n, poll=a.poll, sample_every=a.sample_every,
           accepted=int(acc.group(1)), searchable=int(acc.group(2)),
           p50=float(m.group(1)), p95=float(m.group(2)), max=float(m.group(3)),
           delta={k: after[k] - before[k] for k in before if k != "segments"},
           segments_before=before["segments"], segments_after=after["segments"],
           search={k: dict(n=len(v), p50=statistics.median(v), p95=pc(v, 95), max=max(v)) for k, v in tooks.items()})
with open(os.path.join(HERE, "results", "t4-matrix.jsonl"), "a") as f:
    f.write(json.dumps(rec) + "\n")
print(json.dumps(rec))
