#!/usr/bin/env python3
"""Spatial search benchmark against the local CMR search API.

Subcommands
  candidates --label L            for every query: capture the Elasticsearch query CMR sends,
                                  replay variants of it to count hits, rectangle (MBR)
                                  candidates, LR-accepted candidates and script-evaluated
                                  candidates (also read from Elasticsearch's profiler).
  run --label L [options]         timing run: cold and warm samples through the search API.

Definitions
  cold sample  the granule Elasticsearch container is restarted, the Docker VM page cache is
               dropped, the Elasticsearch JVM is warmed with spatial queries against the
               separate warm-up collection only, then the query is sent once.
  warm sample  the same query repeated immediately after (the first repeat after a cold sample
               is recorded as warm rep 1).
Every request carries a unique CMR-Request-Id; Elasticsearch's own `took` for the granule
query is read from the CMR log line for that id.
Output: results/<label>.jsonl (one line per request), results/<label>.candidates.json
"""
import argparse, json, os, re, subprocess, sys, time, urllib.parse, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "bin"))
import nrepl      # noqa: E402
import queries as Q   # noqa: E402

SEARCH = "http://localhost:3003"
ES = "http://localhost:9210"
LOG = os.path.join(HERE, "logs", "dev-system.log")
ES_CONTAINER = "cmr-perf-gran-es"
WARMUP_ROUNDS = 6


def clj(code):
    vals, failed = nrepl.evaluate(code, quiet=True)
    if failed:
        raise RuntimeError("nREPL evaluation failed: " + code)
    return vals[-1] if vals else None


def http(method, url, body=None, headers=None, timeout=600):
    req = urllib.request.Request(url, data=body.encode() if body else None, method=method,
                                 headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def search(params, rid):
    url = SEARCH + "/granules.json?" + urllib.parse.urlencode(params, safe="[],:")
    t0 = time.monotonic()
    st, h, body = http("GET", url, headers={"CMR-Request-Id": rid, "Client-Id": "perf-bench"})
    wall = (time.monotonic() - t0) * 1000
    return dict(status=st, wall_ms=round(wall, 1), cmr_took=int(h.get("cmr-took", -1)),
                hits=int(h.get("cmr-hits", -1)), timed_out=h.get("cmr-timed-out") == "true",
                bytes=len(body))


def log_offset():
    return os.path.getsize(LOG)


def log_lines(offset):
    with open(LOG, "rb") as f:
        f.seek(offset)
        return f.read().decode("utf-8", "replace").splitlines()


ES_TOOK = re.compile(r"\[([^\]]+)\] INFO \[cmr\.elastic-utils\.search\.es-index\] - Elastic query "
                     r"for concept-type: :granule .* took (\d+) ms\. Connection elapsed: (\d+) ms")
SUMMARY = re.compile(r"\[([^\]]+)\] INFO \[cmr\.search\.services\.query-service\] - Found .* "
                     r"using (\d+) Elasticsearch queries across (\d+) shards")


def es_times(offset):
    """request-id -> dict(es_took, es_conn_elapsed, es_queries, shards) from the CMR log."""
    out = {}
    for line in log_lines(offset):
        m = ES_TOOK.search(line)
        if m:
            out.setdefault(m.group(1), {}).update(es_took=int(m.group(2)),
                                                  es_conn_elapsed=int(m.group(3)))
        m = SUMMARY.search(line)
        if m:
            out.setdefault(m.group(1), {}).update(es_queries=int(m.group(2)),
                                                  shards=int(m.group(3)))
    return out


def io_stat():
    """(read operations, read bytes) of the granule ES container so far, from its cgroup."""
    try:
        out = subprocess.run(["docker", "exec", ES_CONTAINER, "cat", "/sys/fs/cgroup/io.stat"],
                             capture_output=True, text=True, timeout=20).stdout
        rios = sum(int(x) for x in re.findall(r"rios=(\d+)", out))
        rbytes = sum(int(x) for x in re.findall(r"rbytes=(\d+)", out))
        return rios, rbytes
    except Exception:
        return None


# ---------------------------------------------------------------- cold reset
def wait_es():
    while True:
        try:
            st, _, body = http("GET", ES + "/_cluster/health?wait_for_status=yellow"
                               "&wait_for_no_initializing_shards=true&timeout=120s", timeout=130)
            if st == 200 and not json.loads(body)["timed_out"]:
                return
        except Exception:
            pass
        time.sleep(1)


def cold_reset():
    """Restart granule ES, drop the VM page cache, warm the ES JVM on the warm-up index only."""
    subprocess.run(["docker", "restart", ES_CONTAINER], check=True, capture_output=True)
    wait_es()
    subprocess.run(["docker", "run", "--rm", "--privileged", "alpine", "sh", "-c",
                    "sync; echo 3 > /proc/sys/vm/drop_caches"], check=True, capture_output=True)
    took = []
    for rnd in range(WARMUP_ROUNDS):
        t = 0
        for i, p in enumerate(Q.warmup_queries()):
            r = search(p, f"perf-warmup-{rnd}-{i}")
            if r["status"] != 200:
                raise RuntimeError(f"warm-up query failed: {r}")
            t += r["cmr_took"]
        took.append(t)
    return took   # total CMR-Took per warm-up round; should flatten out


# ---------------------------------------------------------------- candidates
DSL = re.compile(r"\[([^\]]+)\] DEBUG \[cmr\.elastic-utils\.search\.es-index\] - Executing against "
                 r"indexes \[ (\S+) \] the elastic query: (\{.*\}) with sort \(")


def captured_dsl(offset, rid):
    """(index, query-as-python-dict) of the granule query CMR sent for request rid."""
    for line in log_lines(offset):
        m = DSL.search(line)
        if m and m.group(1) == rid and "collection_search_alias" not in m.group(2):
            edn = m.group(3).replace("\\", "\\\\").replace('"', '\\"')
            js = clj(f'(cheshire.core/generate-string (clojure.edn/read-string "{edn}"))')
            return m.group(2), json.loads(json.loads(js))
    return None, None


def find_spatial(node):
    """Returns (parent_list, index) of the {bool:{should:[LR, script]}} node, or None."""
    if isinstance(node, dict):
        for v in node.values():
            r = find_spatial(v)
            if r:
                return r
    elif isinstance(node, list):
        for i, v in enumerate(node):
            sh = v.get("bool", {}).get("should") if isinstance(v, dict) else None
            if isinstance(sh, list) and any(isinstance(s, dict) and "script" in s for s in sh):
                return node, i
            r = find_spatial(v)
            if r:
                return r
    return None


def es_count(index, query, profile=False):
    body = {"query": query, "size": 0, "track_total_hits": True}
    if profile:
        body["profile"] = True
    st, _, raw = http("POST", f"{ES}/{index}/_search", json.dumps(body),
                      {"Content-Type": "application/json"})
    d = json.loads(raw)
    if st != 200:
        raise RuntimeError(raw[:500])
    return d


def script_profile(d):
    """Sum over shards of the script query's match_count and time from a profiled response."""
    calls = nanos = 0

    def walk(n):
        nonlocal calls, nanos
        if "script" in n.get("type", "").lower() or "Script" in n.get("type", ""):
            calls += n["breakdown"].get("match_count", 0)
            nanos += n["time_in_nanos"]
        for c in n.get("children", []):
            walk(c)
    for sh in d.get("profile", {}).get("shards", []):
        for s in sh["searches"]:
            for qn in s["query"]:
                walk(qn)
    return calls, nanos


def cmd_candidates(a):
    import copy
    qs = [q for q in Q.queries(a.collections) if q["page_size"] == 0]
    clj("(taoensso.timbre/set-level! :debug)")
    out = {}
    try:
        for q in qs:
            rid = f"perf-cand-{a.label}-{q['id']}"
            off = log_offset()
            r = search(q["params"], rid)
            time.sleep(0.3)
            index, dsl = captured_dsl(off, rid)
            rec = dict(id=q["id"], hits_api=r["hits"], index=index)
            if dsl is None:
                rec["error"] = "no granule query captured"
            else:
                query = dsl["query"]
                rec["hits"] = es_count(index, query)["hits"]["total"]["value"]
                loc = find_spatial(query)
                if loc:
                    parent, i = loc
                    lr = next(s for s in parent[i]["bool"]["should"] if "script" not in s)
                    v = copy.deepcopy(query); p, j = find_spatial(v); p[j] = {"match_all": {}}
                    rec["mbr_candidates"] = es_count(index, v)["hits"]["total"]["value"]
                    v = copy.deepcopy(query); p, j = find_spatial(v); p[j] = lr
                    rec["lr_accepted"] = es_count(index, v)["hits"]["total"]["value"]
                    v = copy.deepcopy(query); p, j = find_spatial(v)
                    p[j] = {"bool": {"must_not": lr}}
                    rec["script_candidates"] = es_count(index, v)["hits"]["total"]["value"]
                    prof = es_count(index, query, profile=True)
                    rec["script_calls_profiled"], rec["script_ns_profiled"] = script_profile(prof)
                    rec["script_hits"] = rec["hits"] - rec["lr_accepted"]
            out[q["id"]] = rec
            print(json.dumps(rec), flush=True)
    finally:
        clj("(taoensso.timbre/set-level! :info)")
    st, _, raw = http("GET", ES + "/_cat/indices?format=json&bytes=b&h=index,pri,docs.count,store.size")
    st2, _, seg = http("GET", ES + "/_cat/segments?format=json&h=index,shard,segment,docs.count")
    segs = {}
    for s in json.loads(seg):
        segs[s["index"]] = segs.get(s["index"], 0) + 1
    json.dump(dict(label=a.label, queries=out, indices=json.loads(raw), segments=segs),
              open(os.path.join(HERE, "results", f"{a.label}.candidates.json"), "w"), indent=1)


# ---------------------------------------------------------------- timing run
def cmd_run(a):
    qs = Q.queries(a.collections)
    if a.only:
        qs = [q for q in qs if re.search(a.only, q["id"])]
    cold_ids = [q for q in qs if re.search(a.cold, q["id"])] if a.cold else []
    clj("(taoensso.timbre/set-level! :info)")
    out_path = os.path.join(HERE, "results", f"{a.label}.jsonl")
    n = [0]
    mem = subprocess.run(["docker", "inspect", ES_CONTAINER, "--format",
                          "{{.HostConfig.Memory}}"], capture_output=True, text=True).stdout.strip()

    def one(q, phase, rep):
        n[0] += 1
        rid = f"perf-{a.label}-{int(time.time())}-{n[0]}"
        off = log_offset()
        io0 = io_stat() if phase == "cold" else None
        r = search(q["params"], rid)
        t_end = time.time()
        io1 = io_stat() if phase == "cold" else None
        if io0 and io1:   # disk reads the container did during this request
            r.update(read_ops=io1[0] - io0[0], read_bytes=io1[1] - io0[1])
        es = {}
        while time.time() - t_end < 3 and "es_queries" not in es:   # log line is written async
            es = es_times(off).get(rid, {})
            if "es_queries" not in es:
                time.sleep(0.05)
        r.update(es)
        r.update(id=q["id"], phase=phase, rep=rep, label=a.label, rid=rid, es_mem_limit=mem,
                 docvalues=a.docvalues,
                 ts=time.strftime("%Y-%m-%dT%H:%M:%S"))
        with open(out_path, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(f"{q['id']:34s} {phase:5s} {rep} took={r['cmr_took']:>7} es={r.get('es_took', '?'):>7} "
              f"hits={r['hits']} {'TIMED-OUT' if r['timed_out'] else ''}", flush=True)

    cold_set = {q["id"] for q in cold_ids}
    for q in qs:
        if q["id"] in cold_set:
            for c in range(1, a.cold_repeats + 1):
                cold_reset()
                one(q, "cold", c)
        else:
            search(q["params"], "perf-prime")     # unrecorded first request
        for w in range(1, a.warm_repeats + 1):
            one(q, "warm", w)


def set_switch():
    """Sets search's spatial-script-use-doc-values from env PERF_DOCVALUES (on/off, default
    off) and returns the value in force, so one process and one index serve both paths."""
    on = os.environ.get("PERF_DOCVALUES", "off") == "on"
    ns = "cmr.search.data.complex-to-simple-converters.spatial"
    clj(f"({ns}/set-spatial-script-use-doc-values! {'true' if on else 'false'})")
    got = clj(f"({ns}/spatial-script-use-doc-values)")
    assert got == ("true" if on else "false"), got
    return "on" if on else "off"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--label", required=True)
    c.add_argument("--collections", nargs="*")
    r = sub.add_parser("run")
    r.add_argument("--label", required=True)
    r.add_argument("--collections", nargs="*")
    r.add_argument("--only", help="regex on query id: run only these")
    r.add_argument("--cold", default=r"\.ps10$|bigbox\.all\.ps0$|none\.all\.ps0$",
                   help="regex on query id: which queries also get cold samples")
    r.add_argument("--cold-repeats", type=int, default=3)
    r.add_argument("--warm-repeats", type=int, default=7)
    a = ap.parse_args()
    a.docvalues = set_switch()
    print("spatial-script-use-doc-values:", a.docvalues, flush=True)
    {"candidates": cmd_candidates, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
