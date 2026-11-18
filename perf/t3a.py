#!/usr/bin/env python3
"""Task 3a: where the remaining cold cost goes. Measurement only; no CMR code change.

Subcommands
  capture --label L --ids ID... [--switch on|off]
        Sends each query through the CMR search API once with Elasticsearch's search slow log
        at 0 ms on the queried index, and saves the exact request body Elasticsearch received
        (results/L.json: id -> {index, body, hits}). The slow log setting is removed afterwards.
  run --label L --plan PLAN.json
        Timing and attribution samples. Each sample, for each state:
          cold    bench.cold_reset() (restart granule ES, drop VM page cache, warm the JVM on the
                  warm-up index only), then the target query once
          swarm   "structures warm": cold_reset(), then the collection's warm-up set (same
                  fields, disjoint area or years, see WARMUPS), then the target query once
          warm    the target repeated right after a cold sample
        Around every target request: cgroup io.stat (bytes and operations read), page-cache
        residency of the target index before and after (tools/Resident.java, reads nothing), and
        the shard request cache hit count. New resident pages are attributed to files and fields
        with the index layout (t3a_attr.py). Output: results/L.jsonl, one line per request, and
        results/L-res/<rid>.json with the raw new-page runs for every attributed request.
  attr --label L      re-run attribution from the saved raw page runs (after a layout fix)

Request modes: "api" = through the CMR search API (CMR-Took, ES took from the CMR log);
"direct" = the captured body POSTed to Elasticsearch (ES took, wall time).
Variants of a captured body: "full" as captured; "noscript" = the cmr_spatial script clause
replaced by match_all (the rectangle and interior-rectangle filters stay).
"""
import argparse, copy, json, os, subprocess, sys, tempfile, time, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "bin"))
import bench          # noqa: E402
import queries as Q   # noqa: E402
import t3a_attr as A  # noqa: E402

ES = bench.ES
RESULTS = os.path.join(HERE, "results")

# Structures-warm warm-up sets: same fields as the targets, but areas disjoint from every
# target box/point of that collection and a 30-day window in another year. Page size 10 except
# the temporal-only query (page size 0, so its fetch does not load the collection's first ten
# granules, which other queries could also return).
OTHER_YEAR = "2019-06-01T00:00:00Z,2019-07-01T00:00:00Z"
WARMUPS = {
    # targets: box -80,-25,-40,5 (South America), box + 2020-06, collection only
    "vnp46a1": [[("bounding_box", "10,-25,50,5")], [("point", "100,20")],
                [("bounding_box", "10,-25,50,5"), ("temporal[]", OTHER_YEAR)],
                [("temporal[]", OTHER_YEAR), ("page_size", "0")]],
    # targets: box -10,35,30,65 (Europe), point -120,37 (California)
    "mod09ga": [[("bounding_box", "-75,-40,-35,-10")], [("point", "135,-25")],
                [("bounding_box", "-75,-40,-35,-10"), ("temporal[]", OTHER_YEAR)],
                [("temporal[]", OTHER_YEAR), ("page_size", "0")]],
    # target: box -125,25,-85,55 (North America); bursts exist in clusters, the warm-up box
    # holds the cluster used for the small-shape queries (queries.py box1_data/point_data)
    "s1bursts": [[("bounding_box", "20,-25,60,5")], [("point", "38,-10")],
                 [("bounding_box", "20,-25,60,5"), ("temporal[]", OTHER_YEAR)],
                 [("temporal[]", OTHER_YEAR), ("page_size", "0")]],
}


def warmup_params(coll):
    cid = Q.COLLECTIONS[coll]["cid"]
    out = []
    for extra in WARMUPS[coll]:
        p = [("collection_concept_id", cid)] + [x for x in extra if x[0] != "page_size"]
        ps = dict(extra).get("page_size", "10")
        out.append(p + [("page_size", ps)])
    return out


def query_by_id(qid):
    return next(q for q in Q.queries() if q["id"] == qid)


# ------------------------------------------------------------------ capture
def docker_since(t):
    out = subprocess.run(["docker", "logs", "--since", f"{t:.3f}", bench.ES_CONTAINER],
                         capture_output=True, text=True).stdout + \
        subprocess.run(["docker", "logs", "--since", f"{t:.3f}", bench.ES_CONTAINER],
                       capture_output=True, text=True).stderr
    return out.splitlines()


def parse_slowlog_source(s):
    for attempt in (lambda x: json.loads(x),
                    lambda x: json.loads(x.replace('\\"', '"')),
                    lambda x: json.loads(json.loads('"' + x + '"'))):
        try:
            return attempt(s)
        except Exception:
            pass
    raise ValueError("cannot parse slowlog source: " + s[:200])


def cmd_capture(a):
    os.environ["PERF_DOCVALUES"] = a.switch
    bench.set_switch()
    out = {}
    for qid in a.ids:
        q = query_by_id(qid)
        index = "1_" + Q.COLLECTIONS[q["coll"]]["cid"].lower().replace("-", "_")
        bench.http("PUT", f"{ES}/{index}/_settings",
                   json.dumps({"index.search.slowlog.threshold.query.trace": "0ms"}),
                   {"Content-Type": "application/json"})
        try:
            time.sleep(0.5)
            t = time.time() - 0.2
            r = bench.search(q["params"], f"perf-t3a-capture-{qid}")
            time.sleep(1.5)
            sources = []
            for line in docker_since(t):
                if "elasticsearch.slowlog.source" in line and f"[{index}]" in line:
                    sources.append(parse_slowlog_source(json.loads(line)["elasticsearch.slowlog.source"]))
            distinct = {json.dumps(s, sort_keys=True) for s in sources}
            if len(distinct) != 1:
                raise RuntimeError(f"{qid}: expected one distinct granule request, got {len(distinct)}")
            out[qid] = dict(index=index, body=sources[0], hits_api=r["hits"], switch=a.switch,
                            shards_logged=len(sources))
            print(qid, index, "hits", r["hits"], "shards", len(sources), flush=True)
        finally:
            bench.http("PUT", f"{ES}/{index}/_settings",
                       json.dumps({"index.search.slowlog.threshold.query.trace": None}),
                       {"Content-Type": "application/json"})
    path = os.path.join(RESULTS, f"{a.label}.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    old.update(out)
    json.dump(old, open(path, "w"), indent=1)


# ------------------------------------------------------------------ variants
def strip_script(node):
    """Returns a copy with every {"script": ...} query clause replaced by match_all."""
    if isinstance(node, dict):
        if set(node) == {"script"} and isinstance(node["script"], dict) and "script" in node["script"]:
            return {"match_all": {}}
        return {k: strip_script(v) for k, v in node.items()}
    if isinstance(node, list):
        return [strip_script(v) for v in node]
    return node


def variant_body(body, variant):
    if variant == "full":
        return body
    if variant == "noscript":
        b = copy.deepcopy(body)
        b["query"] = strip_script(b["query"])
        assert "cmr_spatial" not in json.dumps(b), "script clause left in noscript variant"
        return b
    raise ValueError(variant)


# ------------------------------------------------------------------ one request
def rc_hits():
    st, _, raw = bench.http("GET", ES + "/_nodes/stats/indices/request_cache")
    n = next(iter(json.loads(raw)["nodes"].values()))
    return n["indices"]["request_cache"]["hit_count"]


def resident(path, indexes):
    subprocess.run([os.path.join(HERE, "bin", "resident.sh"), path] + list(indexes), check=True)


def send(item, rid, captured):
    """One target request. Returns a dict of timings."""
    if item["mode"] == "api":
        off = bench.log_offset()
        r = bench.search(query_by_id(item["id"])["params"], rid)
        t_end = time.time()
        es = {}
        while time.time() - t_end < 3 and "es_queries" not in es:
            es = bench.es_times(off).get(rid, {})
            if "es_queries" not in es:
                time.sleep(0.05)
        r.update(es)
        return r
    cap = captured[item["id"]]
    body = variant_body(cap["body"], item.get("variant", "full"))
    index = item.get("index") or cap["index"]
    t0 = time.monotonic()
    st, _, raw = bench.http("POST", f"{ES}/{index}/_search", json.dumps(body),
                            {"Content-Type": "application/json", "X-Opaque-Id": rid})
    wall = (time.monotonic() - t0) * 1000
    d = json.loads(raw)
    if st != 200:
        raise RuntimeError(f"{rid}: {st} {raw[:300]}")
    return dict(status=st, wall_ms=round(wall, 1), es_took=d["took"],
                hits=d["hits"]["total"]["value"], timed_out=d["timed_out"],
                returned=len(d["hits"]["hits"]))


def measured(item, state, rep, label, captured, layout, res_dir, out_path, attribute):
    rid = f"perf-{label}-{int(time.time() * 1000)}"
    index = item.get("index") or captured.get(item["id"], {}).get("index") or \
        "1_" + Q.COLLECTIONS[item["id"].split(".")[0]]["cid"].lower().replace("-", "_")
    rec = dict(id=item["id"], mode=item["mode"], variant=item.get("variant", "full"),
               index=index, state=state, rep=rep, label=label, rid=rid,
               docvalues=os.environ.get("PERF_DOCVALUES", "off"))
    with tempfile.TemporaryDirectory() as td:
        if attribute:
            resident(os.path.join(td, "before"), [index])
        rc0 = rc_hits()
        io0 = bench.io_stat()
        r = send(item, rid, captured)
        io1 = bench.io_stat()
        rc1 = rc_hits()
        if attribute:
            resident(os.path.join(td, "after"), [index])
            newp = A.new_pages(A.read_resident(os.path.join(td, "before")),
                               A.read_resident(os.path.join(td, "after")))
            json.dump({f: runs_of(p) for f, p in newp.items()},
                      open(os.path.join(res_dir, rid + ".json"), "w"))
            s = A.summarize(layout.attribute(newp))
            rec["attr"] = s
    rec.update(r)
    rec.update(read_ops=io1[0] - io0[0], read_bytes=io1[1] - io0[1], rc_hit_delta=rc1 - rc0,
               ts=time.strftime("%Y-%m-%dT%H:%M:%S"))
    with open(out_path, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"{item['id']:28s} {item['mode']:6s} {rec['variant']:8s} {state:5s} {rep} "
          f"took={r.get('cmr_took', '-'):>6} es={r.get('es_took', '?'):>6} hits={r['hits']} "
          f"reads={rec['read_ops']} MB={rec['read_bytes'] / 1e6:.1f} "
          f"attr={rec.get('attr', {}).get('total', 0) / 1e6:.1f} rc+{rec['rc_hit_delta']}",
          flush=True)
    return rec


def runs_of(plist):
    out, run = [], None
    for p in plist:
        if run and p == run[1] + 1:
            run[1] = p
        else:
            if run:
                out.append(run)
            run = [p, p]
    if run:
        out.append(run)
    return out


def run_warmups(coll, label):
    took = []
    for i, p in enumerate(warmup_params(coll)):
        r = bench.search(p, f"perf-{label}-swarmup-{i}")
        if r["status"] != 200:
            raise RuntimeError(f"structures warm-up failed: {r}")
        took.append((r["cmr_took"], r["hits"]))
    return took


def segments_of(index):
    st, _, raw = bench.http("GET", f"{ES}/_cat/segments/{index}?format=json&h=shard,segment,docs.count,size&bytes=b")
    return sorted((s["shard"], s["segment"], s["docs.count"]) for s in json.loads(raw))


def cmd_run(a):
    plan = json.load(open(a.plan))
    os.environ["PERF_DOCVALUES"] = plan.get("switch", "on")
    bench.set_switch()
    bench.clj("(taoensso.timbre/set-level! :info)")
    captured = {}
    for c in plan.get("captured", []):
        captured.update(json.load(open(os.path.join(RESULTS, c))))
    out_path = os.path.join(RESULTS, f"{a.label}.jsonl")
    res_dir = os.path.join(RESULTS, f"{a.label}-res")
    os.makedirs(res_dir, exist_ok=True)
    done = set()
    if os.path.exists(out_path):   # resumable: skip (item, state, rep) already recorded
        for line in open(out_path):
            r = json.loads(line)
            done.add((r["id"], r["mode"], r["variant"], r["index"], r["state"], r["rep"]))
    layouts, segs0 = {}, {}

    def layout_for(index):
        if index not in layouts:
            p = os.path.join(RESULTS, f"t3a-layout-{index}.jsonl")
            if not os.path.exists(p):
                with open(p, "w") as f:
                    subprocess.run([os.path.join(HERE, "bin", "layout.sh"), index], stdout=f, check=True)
            layouts[index] = A.IndexLayout(p)
            segs0[index] = segments_of(index)
        return layouts[index]

    for item in plan["items"]:
        index = item.get("index") or captured.get(item["id"], {}).get("index") or \
            "1_" + Q.COLLECTIONS[item["id"].split(".")[0]]["cid"].lower().replace("-", "_")
        key = (item["id"], item["mode"], item.get("variant", "full"), index)
        layout = layout_for(index) if item.get("attribute", True) else None
        n = item.get("samples", 3)
        for state in item.get("states", ["cold", "swarm", "warm"]):
            if state == "warm":
                continue   # warm samples follow each cold sample
            for rep in range(1, n + 1):
                if key + (state, rep) in done:
                    continue
                bench.cold_reset()
                if state == "swarm":
                    w = run_warmups(item["id"].split(".")[0], a.label)
                    with open(out_path + ".warmups", "a") as f:
                        f.write(json.dumps(dict(id=item["id"], rep=rep, warmups=w)) + "\n")
                measured(item, state, rep, a.label, captured, layout, res_dir, out_path,
                         item.get("attribute", True))
                if state == "cold" and "warm" in item.get("states", ["cold", "swarm", "warm"]):
                    for w in range(1, item.get("warm_repeats", 3) + 1):
                        if key + ("warm", (rep - 1) * 10 + w) in done:
                            continue
                        measured(item, "warm", (rep - 1) * 10 + w, a.label, captured, layout,
                                 res_dir, out_path, False)
    for index, s0 in segs0.items():
        if segments_of(index) != s0:
            print(f"WARNING: segments of {index} changed during the run; layout may be stale",
                  flush=True)
    print("run complete", flush=True)


def cmd_attr(a):
    out_path = os.path.join(RESULTS, f"{a.label}.jsonl")
    res_dir = os.path.join(RESULTS, f"{a.label}-res")
    layouts, rows = {}, []
    for line in open(out_path):
        r = json.loads(line)
        p = os.path.join(res_dir, r["rid"] + ".json")
        if os.path.exists(p):
            idx = r["index"]
            if idx not in layouts:
                layouts[idx] = A.IndexLayout(os.path.join(RESULTS, f"t3a-layout-{idx}.jsonl"))
            raw = json.load(open(p))
            newp = {f: [x for a_, b_ in runs for x in range(a_, b_ + 1)] for f, runs in raw.items()}
            r["attr"] = A.summarize(layouts[idx].attribute(newp))
        rows.append(r)
    with open(out_path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("--label", required=True)
    c.add_argument("--ids", nargs="+", required=True)
    c.add_argument("--switch", default="on")
    r = sub.add_parser("run")
    r.add_argument("--label", required=True)
    r.add_argument("--plan", required=True)
    t = sub.add_parser("attr")
    t.add_argument("--label", required=True)
    a = ap.parse_args()
    {"capture": cmd_capture, "run": cmd_run, "attr": cmd_attr}[a.cmd](a)


if __name__ == "__main__":
    main()
