#!/usr/bin/env python3
"""Task 7 write soaks at a short refresh interval. Output in results/t7/.

  direct --label L --indexes I... [--rate 20] [--seconds 7200] [--interval 200ms]
      Writes straight to Elasticsearch, into every index at RATE documents a second each: each
      write re-indexes one existing document of the index (same id and source, so the granule
      count and every query's results stay the same; the old copy becomes a deleted document).
      The documents are a 1-in-20 sample of every shard of the source index, chosen by id hash. Every 20th
      write is followed until a search returns the new version (index response -> searchable).
      Alongside: Elasticsearch counters per index every 60 s, and every 30 s the captured
      requests of the collection sent to each index (warm search time under writes).
      This measures Elasticsearch's part (refresh, segments, merges) on each layout. It does
      not go through CMR.
  cmr --label L [--pool 6000] [--cycles 24] [--rate 20] [--interval 200ms] [--skip on|off]
      Through the CMR ingest API into the real VNP46A1 index: POOL synthetic granules, ingested
      CYCLES times over (cycle 1 creates them, later cycles are new revisions), so the
      collection never holds more than 3,000,000 + POOL granules. For every granule: time from
      the ingest response to the first search response that returns the new revision
      (granule_ur + updated_since = send time, polled every 50 ms, as ingest_latency.py polls).
      Alongside: the Task 4 search probe (box and plain, CMR-Took, every 0.5 s) and
      Elasticsearch counters every 60 s.
"""
import argparse, datetime, http.client, json, math, os, sys, threading, time, urllib.parse, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "bin"))
OUT = os.path.join(HERE, "results", "t7")
os.makedirs(OUT, exist_ok=True)
ES_HOST, ES_PORT = "localhost", 9210
ES = f"http://{ES_HOST}:{ES_PORT}"
REAL = "1_c2980666614_laads"
wlock = threading.Lock()


def jget(url, body=None, method=None, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 method=method or ("POST" if body is not None else "GET"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def emit(path, rec):
    with wlock, open(path, "a") as f:
        f.write(json.dumps(rec) + "\n")


def es_stats(index):
    t = jget(f"{ES}/{index}/_stats/refresh,merge,segments,indexing,store,docs")["_all"]["primaries"]
    return dict(index=index, t=round(time.time(), 1), segments=t["segments"]["count"],
                refreshes=t["refresh"]["total"], refresh_ms=t["refresh"]["total_time_in_millis"],
                merges=t["merges"]["total"], merge_ms=t["merges"]["total_time_in_millis"],
                merging_now=t["merges"]["current"], merged_bytes=t["merges"]["total_size_in_bytes"],
                indexed=t["indexing"]["index_total"], index_ms=t["indexing"]["index_time_in_millis"],
                store_bytes=t["store"]["size_in_bytes"], docs=t["docs"]["count"], deleted=t["docs"]["deleted"])


def monitor(indexes, path, stop, every=60):
    while True:
        for ix in indexes:
            try:
                emit(path, es_stats(ix))
            except Exception as e:
                emit(path, dict(index=ix, t=time.time(), error=str(e)[:200]))
        if stop.wait(every):
            return


def set_interval(index, v):
    jget(f"{ES}/{index}/_settings", {"index": {"refresh_interval": v}}, "PUT")


def pct(v, p):
    s = sorted(v)
    return s[max(1, math.ceil(p / 100 * len(s))) - 1] if s else None


# ------------------------------------------------------------------ direct
def cmd_direct(a):
    import t7
    base = os.path.join(OUT, a.label)
    src = t7.SRC[t7.coll_of(a.indexes[0])]
    need = int(a.rate * a.seconds) + 100
    # 5 slices of 100: Elasticsearch gives slice k of a 5-shard index to shard k, so this is
    # one twentieth of every shard, chosen by a hash of the id; then interleave the shards
    per = []
    for k in range(5):
        got, sid = [], None
        r = jget(f"{ES}/{src}/_search?scroll=5m", {"size": 2000, "slice": {"id": k, "max": 100},
                                                   "sort": ["_doc"], "query": {"match_all": {}}})
        while r["hits"]["hits"] and len(got) < need // 5 + 1:
            got += [(h["_id"], json.dumps(h["_source"]).encode()) for h in r["hits"]["hits"]]
            sid = r["_scroll_id"]
            r = jget(f"{ES}/_search/scroll", {"scroll": "5m", "scroll_id": sid})
        if sid:
            jget(f"{ES}/_search/scroll", {"scroll_id": sid}, "DELETE")
        per.append(got)
    pool = [d for group in zip(*per) for d in group]
    pool = pool[:need]
    assert len(pool) >= a.rate * a.seconds, f"pool {len(pool)} smaller than writes needed"
    print(f"pool {len(pool)} documents from {src}", flush=True)
    cap = json.load(open(os.path.join(HERE, "results", "t3a-requests-on.json")))
    bodies = {q: json.dumps(cap[q]["body"]).encode() for q in t7.QUERIES[t7.coll_of(a.indexes[0])]}
    for ix in a.indexes:
        set_interval(ix, a.interval)
        emit(base + ".monitor.jsonl", dict(es_stats(ix), mark="start"))
    stop = threading.Event()
    t_end = time.monotonic() + a.seconds

    def follow(ix, i, _id, version, t_resp, index_ms):
        c = http.client.HTTPConnection(ES_HOST, ES_PORT, timeout=60)
        q = json.dumps({"query": {"ids": {"values": [_id]}}, "version": True, "_source": False, "size": 1})
        polls, rec = 0, dict(index=ix, n=i, t=round(time.time(), 2), index_ms=index_ms)
        while time.monotonic() - t_resp < 60:
            c.request("POST", f"/{ix}/_search", q, {"Content-Type": "application/json"})
            h = json.loads(c.getresponse().read())["hits"]["hits"]
            polls += 1
            if h and h[0]["_version"] >= version:
                rec["searchable_ms"] = round((time.monotonic() - t_resp) * 1000, 1)
                break
            time.sleep(0.02)
        rec["polls"] = polls
        emit(base + ".writes.jsonl", rec)

    def writer(ix):
        c = http.client.HTTPConnection(ES_HOST, ES_PORT, timeout=120)
        t0, i, errors = time.monotonic(), 0, 0
        while time.monotonic() < t_end:
            t_sched = t0 + i / a.rate
            d = t_sched - time.monotonic()
            if d > 0:
                time.sleep(d)
            _id, body = pool[i]
            ts = time.monotonic()
            try:
                c.request("PUT", f"/{ix}/_doc/{urllib.parse.quote(_id, safe='')}", body,
                          {"Content-Type": "application/json"})
                resp = c.getresponse()
                r = json.loads(resp.read())
                tr = time.monotonic()
                if resp.status not in (200, 201):
                    raise RuntimeError(str(r)[:200])
                if i % 20 == 0:
                    threading.Thread(target=follow, daemon=True,
                                     args=(ix, i, _id, r["_version"], tr, round((tr - ts) * 1000, 1))).start()
                if tr - t_sched > 1:
                    emit(base + ".late.jsonl", dict(index=ix, n=i, t=time.time(), lag_s=round(tr - t_sched, 2)))
            except Exception as e:
                errors += 1
                emit(base + ".errors.jsonl", dict(index=ix, n=i, t=time.time(), error=str(e)[:300]))
                c = http.client.HTTPConnection(ES_HOST, ES_PORT, timeout=120)
            i += 1
        emit(base + ".monitor.jsonl", dict(index=ix, t=time.time(), mark="writer-done", written=i, errors=errors))

    def probe():
        c = http.client.HTTPConnection(ES_HOST, ES_PORT, timeout=300)
        while not stop.is_set():
            for ix in a.indexes:
                for q, b in bodies.items():
                    try:
                        t0 = time.monotonic()
                        c.request("POST", f"/{ix}/_search", b, {"Content-Type": "application/json"})
                        d = json.loads(c.getresponse().read())
                        emit(base + ".probe.jsonl", dict(index=ix, id=q, t=round(time.time(), 1), es_took=d["took"],
                                                         wall_ms=round((time.monotonic() - t0) * 1000, 1),
                                                         hits=d["hits"]["total"]["value"]))
                    except Exception as e:
                        emit(base + ".probe.jsonl", dict(index=ix, id=q, t=time.time(), error=str(e)[:200]))
                        c = http.client.HTTPConnection(ES_HOST, ES_PORT, timeout=300)
            stop.wait(30)

    ths = [threading.Thread(target=writer, args=(ix,)) for ix in a.indexes]
    side = [threading.Thread(target=monitor, args=(a.indexes, base + ".monitor.jsonl", stop)),
            threading.Thread(target=probe)]
    for t in side + ths:
        t.start()
    for t in ths:
        t.join()
    time.sleep(3)
    stop.set()
    for t in side:
        t.join()
    for ix in a.indexes:
        set_interval(ix, "1s")
        emit(base + ".monitor.jsonl", dict(es_stats(ix), mark="end"))
        jget(f"{ES}/{ix}/_flush", method="POST")
        t7.wait_merges(ix)
        jget(f"{ES}/{ix}/_flush", method="POST")
        t7.record(ix, "after-soak", soak=a.label)
        emit(base + ".monitor.jsonl", dict(es_stats(ix), mark="settled"))
    rows = [json.loads(l) for l in open(base + ".writes.jsonl")]
    for ix in a.indexes:
        v = [r["searchable_ms"] for r in rows if r["index"] == ix and "searchable_ms" in r]
        n = sum(1 for r in rows if r["index"] == ix)
        print(f"{ix}: followed {n}, searchable {len(v)}, p50 {pct(v, 50)} p95 {pct(v, 95)} max {max(v) if v else None}", flush=True)


# ------------------------------------------------------------------ cmr
def cmd_cmr(a):
    import nrepl
    import queries as Q
    base = os.path.join(OUT, a.label)
    cid = Q.COLLECTIONS["vnp46a1"]["cid"]
    path = os.path.join(HERE, "data", f"ingest-{a.label}.jsonl")
    first = 900_000_000 + a.offset
    vals, failed = nrepl.evaluate(
        f'(do (do (remove-ns (quote perf-load)) (remove-ns (quote perf-gen)) (load-file "{HERE}/clj/perf_gen.clj") '
        f'(load-file "{HERE}/clj/perf_load.clj")) (reset! perf-load/perf-dir "{HERE}") '
        f'(perf-load/dump-json! :vnp46a1 {first} {first + a.pool} "{path}"))', quiet=True)
    if failed:
        sys.exit("could not generate granules")
    rows = [json.loads(l) for l in open(path)]
    skip = "true" if a.skip == "on" else "false"
    nrepl.evaluate(f"(cmr.indexer.config/set-indexer-skip-granule-association-lookup! {skip})", quiet=True)
    set_interval(REAL, a.interval)
    time.sleep(2)
    emit(base + ".monitor.jsonl", dict(es_stats(REAL), mark="start", skip=a.skip, interval=a.interval))
    stop = threading.Event()
    box = (f"http://localhost:3003/granules.json?collection_concept_id={cid}&bounding_box=-80,-25,-40,5&page_size=10")
    plain = f"http://localhost:3003/granules.json?collection_concept_id={cid}&page_size=10"

    def hget(method, url, body=None, headers=None):
        req = urllib.request.Request(url, data=body.encode() if body else None, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
        except urllib.error.HTTPError as e:
            return e.code, {}, e.read()

    def probe():
        while not stop.is_set():
            for k, u in (("box", box), ("plain", plain)):
                try:
                    st, h, _ = hget("GET", u)
                    emit(base + ".probe.jsonl", dict(q=k, t=round(time.time(), 1), cmr_took=int(h.get("cmr-took", -1)),
                                                     hits=int(h.get("cmr-hits", -1))))
                except Exception as e:
                    emit(base + ".probe.jsonl", dict(q=k, t=time.time(), error=str(e)[:200]))
            stop.wait(0.5)

    def one(r, cycle, i, t_sched):
        t_wall = datetime.datetime.now(datetime.timezone.utc)
        t_send = time.monotonic()
        st, _, body = hget("PUT", f"http://localhost:3002/providers/{r['provider-id']}/granules/"
                           + urllib.parse.quote(r["native-id"], safe=""), r["metadata"],
                           {"Content-Type": r["format"], "Accept": "application/json",
                            "Authorization": "mock-echo-system-token"})
        t_resp = time.monotonic()
        rec = dict(cycle=cycle, i=i, t=round(time.time(), 2), status=st,
                   ingest_ms=round((t_resp - t_send) * 1000, 1), sched_lag_ms=round((t_send - t_sched) * 1000, 1))
        if st in (200, 201):
            try:
                rec["revision"] = json.loads(body).get("revision-id")
            except Exception:
                pass
            since = t_wall.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t_wall.microsecond // 1000:03d}Z"
            url = (f"http://localhost:3003/granules.json?page_size=1&collection_concept_id={cid}&granule_ur="
                   + urllib.parse.quote(r["native-id"], safe="") + "&updated_since=" + since)
            polls = 0
            while time.monotonic() - t_resp < 120:
                _, h, _ = hget("GET", url)
                polls += 1
                if h.get("cmr-hits") == "1":
                    rec["searchable_ms"] = round((time.monotonic() - t_resp) * 1000, 1)
                    break
                time.sleep(0.05)
            rec["polls"] = polls
        else:
            rec["error"] = body[:200].decode("utf-8", "replace")
        emit(base + ".ingest.jsonl", rec)

    side = [threading.Thread(target=monitor, args=([REAL], base + ".monitor.jsonl", stop)),
            threading.Thread(target=probe)]
    for t in side:
        t.start()
    threads, t0, n = [], time.monotonic(), 0
    for cycle in range(1, a.cycles + 1):
        for i, r in enumerate(rows):
            t_sched = t0 + n / a.rate
            d = t_sched - time.monotonic()
            if d > 0:
                time.sleep(d)
            t = threading.Thread(target=one, args=(r, cycle, i, t_sched))
            t.start()
            threads.append(t)
            n += 1
        threads = [t for t in threads if t.is_alive()]
        print(f"cycle {cycle} sent, {len(threads)} still in flight, {time.monotonic() - t0:.0f} s", flush=True)
    for t in threads:
        t.join()
    stop.set()
    for t in side:
        t.join()
    set_interval(REAL, "1s")
    nrepl.evaluate("(cmr.indexer.config/set-indexer-skip-granule-association-lookup! false)", quiet=True)
    emit(base + ".monitor.jsonl", dict(es_stats(REAL), mark="end"))
    res = [json.loads(l) for l in open(base + ".ingest.jsonl")]
    ok = [r["searchable_ms"] for r in res if "searchable_ms" in r]
    print(f"{a.label}: sent {len(res)}; accepted {sum(r['status'] in (200, 201) for r in res)}; searchable {len(ok)}; "
          f"p50 {pct(ok, 50)} p95 {pct(ok, 95)} max {max(ok) if ok else None}; "
          f"ingest response p50 {pct([r['ingest_ms'] for r in res], 50)} p95 {pct([r['ingest_ms'] for r in res], 95)}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("direct")
    d.add_argument("--label", required=True); d.add_argument("--indexes", nargs="+", required=True)
    d.add_argument("--rate", type=float, default=20); d.add_argument("--seconds", type=int, default=7200)
    d.add_argument("--interval", default="200ms")
    c = sub.add_parser("cmr")
    c.add_argument("--label", required=True); c.add_argument("--pool", type=int, default=6000)
    c.add_argument("--cycles", type=int, default=24); c.add_argument("--rate", type=float, default=20)
    c.add_argument("--interval", default="200ms"); c.add_argument("--skip", default="off")
    c.add_argument("--offset", type=int, default=2_000_000)
    a = ap.parse_args()
    {"direct": cmd_direct, "cmr": cmd_cmr}[a.cmd](a)
