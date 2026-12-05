#!/usr/bin/env python3
"""Ingest-to-searchable baseline (for Task 4).

Ingests N synthetic granules through the ingest API at a steady rate and, for each, measures
the time from the ingest response to the first search response that returns the granule
(granule_ur + collection search as a guest, polled every POLL seconds). Granule indexes start
at 900,000,000, far above anything bulk-loaded, so every granule is new.

usage: ingest_latency.py --label L [--n 300] [--rate 5] [--collection vnp46a1]
Output: results/<label>.ingest.jsonl and a p50/p95/max summary on stdout.
"""
import argparse, json, math, os, sys, threading, time, urllib.parse, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "bin"))
import nrepl   # noqa: E402
import queries as Q   # noqa: E402

POLL = 0.05
START = 900_000_000


def http(method, url, body=None, headers=None):
    req = urllib.request.Request(url, data=body.encode() if body else None, method=method,
                                 headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {}, e.read()


def pct(v, p):
    s = sorted(v)
    return s[max(1, math.ceil(p / 100 * len(s))) - 1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--rate", type=float, default=5.0, help="granules per second")
    ap.add_argument("--collection", default="vnp46a1")
    ap.add_argument("--offset", type=int, default=0, help="added to the first granule index")
    ap.add_argument("--poll", type=float, default=POLL, help="seconds between searches for a granule")
    ap.add_argument("--sample-every", type=int, default=1,
                    help="search only for every Kth granule (keeps search load down at high rates)")
    a = ap.parse_args()
    cid = Q.COLLECTIONS[a.collection]["cid"]
    path = os.path.join(HERE, "data", f"ingest-{a.label}.jsonl")
    first = START + a.offset
    vals, failed = nrepl.evaluate(
        f'(do (do (remove-ns (quote perf-load)) (remove-ns (quote perf-gen)) (load-file "{HERE}/clj/perf_gen.clj") '
        f'(load-file "{HERE}/clj/perf_load.clj")) (reset! perf-load/perf-dir "{HERE}") '
        f'(perf-load/dump-json! :{a.collection} {first} {first + a.n} "{path}"))', quiet=True)
    if failed:
        sys.exit("could not generate granules")
    rows = [json.loads(l) for l in open(path)]
    results, lock = [], threading.Lock()

    def one(r, t_sched, sampled):
        t_send = time.monotonic()
        st, _, body = http("PUT", f"http://localhost:3002/providers/{r['provider-id']}/granules/"
                           + urllib.parse.quote(r["native-id"], safe=""), r["metadata"],
                           {"Content-Type": r["format"], "Accept": "application/json",
                            "Authorization": "mock-echo-system-token"})
        t_resp = time.monotonic()
        rec = dict(native_id=r["native-id"], status=st, ingest_ms=round((t_resp - t_send) * 1000, 1),
                   sched_lag_ms=round((t_send - t_sched) * 1000, 1))
        if st in (200, 201) and sampled:
            url = ("http://localhost:3003/granules.json?page_size=1&collection_concept_id=" + cid
                   + "&granule_ur=" + urllib.parse.quote(r["native-id"], safe=""))
            polls = 0
            while time.monotonic() - t_resp < 120:
                _, h, _ = http("GET", url)
                polls += 1
                if h.get("cmr-hits") == "1":
                    rec["searchable_ms"] = round((time.monotonic() - t_resp) * 1000, 1)
                    break
                time.sleep(a.poll)
            rec["polls"] = polls
        elif st not in (200, 201):
            rec["error"] = body[:200].decode("utf-8", "replace")
        with lock:
            results.append(rec)

    threads, t0 = [], time.monotonic()
    for i, r in enumerate(rows):
        t_sched = t0 + i / a.rate
        while time.monotonic() < t_sched:
            time.sleep(0.001)
        t = threading.Thread(target=one, args=(r, t_sched, i % a.sample_every == 0))
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
    with open(os.path.join(HERE, "results", f"{a.label}.ingest.jsonl"), "w") as f:
        for rec in results:
            f.write(json.dumps(rec) + "\n")
    ok = [r["searchable_ms"] for r in results if "searchable_ms" in r]
    ing = [r["ingest_ms"] for r in results]
    print(f"{a.label}: sent {len(rows)} at {a.rate}/s over {time.monotonic()-t0:.0f} s; "
          f"ingest accepted {sum(r['status'] in (200, 201) for r in results)}; "
          f"became searchable {len(ok)} of {sum(1 for r in results if 'polls' in r)} searched for; "
          f"send lag p95 {pct([r['sched_lag_ms'] for r in results], 95)} ms")
    if ok:
        print(f"  ingest response time ms: p50 {pct(ing, 50)} p95 {pct(ing, 95)} max {max(ing)}")
        print(f"  ingest response -> searchable ms: p50 {pct(ok, 50)} p95 {pct(ok, 95)} max {max(ok)}")


if __name__ == "__main__":
    main()
