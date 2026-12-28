#!/usr/bin/env python3
"""Task 8 spike: Elasticsearch geo_shape against CMR's spatial script, VNP46A1 only.

  build            copy the real VNP46A1 index to t8_vnp_geo with two extra geo_shape fields,
                   filled by an ingest pipeline from each granule's stored `ords`:
                     geo_raw  the polygon's own vertices (edges become flat lat/lon lines)
                     geo_d8   every edge densified along its great circle into 8 segments
  diff             for a fixed set of boxes and points: CMR's logic (rectangle filter AND
                   (interior rectangle OR spatial script)) against a geo_shape intersects query
                   on each field, counted per query as hits / missed by geo / extra in geo.
                   Writes results/t8/diff.jsonl.
  requests         writes results/t8/t3a-requests-on.json (captured requests plus geo variants)
                   and plans/t8-cold.json for `t7.py run --dir t8 --label cold --plan ...`.
  usage            per-field disk usage of the copy -> results/t8/disk-usage.json
  delete           deletes t8_vnp_geo and the pipeline
"""
import argparse
import copy
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "bin"))
from t3a_diag import http, describe  # noqa: E402

SRC, NAME, PIPE, K = "1_c2980666614_laads", "t8_vnp_geo", "t8-geo", 8
OUT = os.path.join(HERE, "results", "t8")
os.makedirs(OUT, exist_ok=True)

PAINLESS = """
def info = ctx['ords-info']; def o = ctx.ords;
if (info == null || info.size() != 2 || info[0] != 1) { throw new IllegalArgumentException('not a single geodetic polygon: ' + info); }
int n = (int)(o.size() / 2);
List raw = new ArrayList(); List den = new ArrayList();
for (int i = 0; i < n - 1; i++) {
  double lon1 = o[2*i] / 1e7; double lat1 = o[2*i+1] / 1e7;
  double lon2 = o[2*i+2] / 1e7; double lat2 = o[2*i+3] / 1e7;
  raw.add([lon1, lat1]); den.add([lon1, lat1]);
  if (lon1 == lon2) {
    for (int k = 1; k < params.k; k++) { den.add([lon1, lat1 + (lat2 - lat1) * k / (double) params.k]); }
  } else if (!(Math.abs(lat1) == 90.0 && Math.abs(lat2) == 90.0)) {
    double a1 = Math.toRadians(lat1); double b1 = Math.toRadians(lon1);
    double a2 = Math.toRadians(lat2); double b2 = Math.toRadians(lon2);
    double x1 = Math.cos(a1)*Math.cos(b1); double y1 = Math.cos(a1)*Math.sin(b1); double z1 = Math.sin(a1);
    double x2 = Math.cos(a2)*Math.cos(b2); double y2 = Math.cos(a2)*Math.sin(b2); double z2 = Math.sin(a2);
    double d = x1*x2 + y1*y2 + z1*z2; if (d > 1) { d = 1; } if (d < -1) { d = -1; }
    double w = Math.acos(d);
    double lo = Math.min(lon1, lon2); double hi = Math.max(lon1, lon2);
    for (int k = 1; k < params.k && w >= 1e-12; k++) {
      double f = k / (double) params.k;
      double p = Math.sin((1 - f) * w) / Math.sin(w); double q = Math.sin(f * w) / Math.sin(w);
      double x = p*x1 + q*x2; double y = p*y1 + q*y2; double z = p*z1 + q*z2;
      double lon = Math.toDegrees(Math.atan2(y, x)); double lat = Math.toDegrees(Math.atan2(z, Math.sqrt(x*x + y*y)));
      if (lon < lo) { lon = lo; } if (lon > hi) { lon = hi; }
      den.add([lon, lat]);
    }
  }
}
raw.add(raw[0]); den.add(den[0]);
ctx.geo_raw = ['type': 'Polygon', 'coordinates': [raw]];
ctx.geo_d8 = ['type': 'Polygon', 'coordinates': [den]];
"""


def build():
    st, r = http("PUT", f"/_ingest/pipeline/{PIPE}",
                 {"processors": [{"script": {"lang": "painless", "source": PAINLESS, "params": {"k": K}}}]})
    assert st == 200, r
    _, m = http("GET", f"/{SRC}/_mapping")
    _, s = http("GET", f"/{SRC}/_settings")
    idx = s[SRC]["settings"]["index"]
    mp = m[SRC]["mappings"]
    mp["properties"]["geo_raw"] = {"type": "geo_shape"}
    mp["properties"]["geo_d8"] = {"type": "geo_shape"}
    http("DELETE", f"/{NAME}")
    st, r = http("PUT", f"/{NAME}", {"settings": {"index": {
        "number_of_shards": idx["number_of_shards"], "number_of_replicas": idx["number_of_replicas"],
        "refresh_interval": idx.get("refresh_interval", "1s")}}, "mappings": mp})
    assert st == 200, r
    t0 = time.time()
    st, r = http("POST", "/_reindex?slices=5&refresh=true&wait_for_completion=true",
                 {"source": {"index": SRC, "size": 2000}, "dest": {"index": NAME, "pipeline": PIPE}})
    assert st == 200 and not r.get("failures"), str(r)[:2000]
    http("POST", f"/{NAME}/_flush")
    while True:
        _, ms = http("GET", f"/{NAME}/_stats/merge")
        if ms["_all"]["primaries"]["merges"]["current"] == 0:
            break
        time.sleep(5)
    http("POST", f"/{NAME}/_flush")
    time.sleep(12)
    d = describe(NAME)
    d.update(stage="built", reindex_seconds=round(time.time() - t0), reindexed=r.get("total"), k=K)
    _, sd = http("GET", f"/{SRC}/_stats/store")
    d["source_store_bytes"] = sd["_all"]["primaries"]["store"]["size_in_bytes"]
    with open(os.path.join(OUT, "indexes.jsonl"), "a") as f:
        f.write(json.dumps(d) + "\n")
    print({k: d[k] for k in ("granules", "store_bytes", "source_store_bytes", "segments", "reindex_seconds")})


def rng(field, **kw):
    return {"range": {field: kw}}


def rect_cond(p, w, n, e, s):
    """CMR's br->cond for a query rectangle that does not cross the antimeridian (as captured)."""
    lon = {"bool": {"must": [rng(f"{p}-west-doc-values", gte=-180, lte=e),
                             rng(f"{p}-east-doc-values", gte=w, lte=180)]}}
    cross = {"bool": {"must": [{"term": {f"{p}-crosses-antimeridian": True}},
                               {"bool": {"should": [rng(f"{p}-west-doc-values", gte=-180, lte=e),
                                                    rng(f"{p}-east-doc-values", gte=w, lte=180)],
                                         "minimum_should_match": 1}}]}}
    return {"bool": {"must": [rng(f"{p}-north-doc-values", gte=s, lte=90.0),
                              rng(f"{p}-south-doc-values", gte=-90.0, lte=n),
                              {"bool": {"should": [cross, lon], "minimum_should_match": 1}}]}}


def st(v):
    return str(int(round(v * 1e7)))


def cmr_cond(q):
    if q["kind"] == "box":
        w, n, e, s = q["w"], q["n"], q["e"], q["s"]
        params = {"ords-info": "3,4", "ords": ",".join(map(st, (w, n, e, s)))}
    else:
        w = e = q["lon"]
        n = s = q["lat"]
        params = {"ords-info": "4,2", "ords": ",".join(map(st, (q["lon"], q["lat"])))}
    params["ords-source"] = "doc-values"
    script = {"script": {"script": {"source": "spatial", "lang": "cmr_spatial", "params": params}}}
    return {"bool": {"must": [rect_cond("mbr", w, n, e, s),
                              {"bool": {"should": [rect_cond("lr", w, n, e, s), script],
                                        "minimum_should_match": 1}}]}}


def geo_cond(q, field):
    if q["kind"] == "box":
        shape = {"type": "envelope", "coordinates": [[q["w"], q["n"]], [q["e"], q["s"]]]}
    else:
        shape = {"type": "point", "coordinates": [q["lon"], q["lat"]]}
    return {"geo_shape": {field: {"shape": shape, "relation": "intersects"}}}


def queries():
    r = random.Random(8)
    qs = [dict(kind="box", group="benchmark", w=-80.0, n=5.0, e=-40.0, s=-25.0)]
    for _ in range(60):
        w = r.randrange(-180, 170, 10)
        s = r.randrange(-90, 80, 10)
        qs.append(dict(kind="box", group="aligned", w=float(w), s=float(s),
                       e=float(min(180, w + 10 * r.randint(1, 5))), n=float(min(90, s + 10 * r.randint(1, 4)))))
    for _ in range(150):
        ww, hh = r.choice([0.5, 2, 7, 15, 33, 60]), r.choice([0.5, 2, 7, 15, 33])
        w = round(r.uniform(-180, 180 - ww), 4)
        s = round(r.uniform(-90, 90 - hh), 4)
        qs.append(dict(kind="box", group="random", w=w, s=s, e=round(w + ww, 4), n=round(s + hh, 4)))
    # a thin box in the middle of a tile's longitude span, just poleward of a tile boundary
    for lat in (20, 40, 50, 60, 70, 80):
        for delta in (0.001, 0.005, 0.02, 0.05, 0.09, 0.3):
            for sign in (1, -1):
                lon = r.randrange(-180, 170, 10) + 5
                a, b = sign * (lat + delta), sign * (lat + delta + 0.0005)
                qs.append(dict(kind="box", group="near-edge", w=lon - 0.5, e=lon + 0.5,
                               s=min(a, b), n=max(a, b), lat=lat, delta=delta))
                qs.append(dict(kind="point", group="near-edge", lon=float(lon), lat=sign * (lat + delta),
                               tile_lat=lat, delta=delta))
    for _ in range(100):
        qs.append(dict(kind="point", group="random", lon=round(r.uniform(-180, 180), 4),
                       lat=round(r.uniform(-90, 90), 4)))
    return qs


def count(body):
    st_, r = http("POST", f"/{NAME}/_count", {"query": body})
    assert st_ == 200, r
    return r["count"]


def diff():
    out = os.path.join(OUT, "diff.jsonl")
    with open(out, "w") as f:
        for i, q in enumerate(queries()):
            c = cmr_cond(q)
            rec = dict(q, i=i, cmr=count(c))
            for fld in ("geo_raw", "geo_d8"):
                g = geo_cond(q, fld)
                rec[fld] = dict(hits=count(g),
                                missed=count({"bool": {"must": [c], "must_not": [g]}}),
                                extra=count({"bool": {"must": [g], "must_not": [c]}}))
            f.write(json.dumps(rec) + "\n")
            f.flush()
            if rec["geo_raw"]["missed"] or rec["geo_raw"]["extra"] or rec["geo_d8"]["missed"] or rec["geo_d8"]["extra"] or i == 0:
                print(json.dumps(rec))
    print("wrote", out)


def requests():
    cap = json.load(open(os.path.join(HERE, "results", "t3a-requests-on.json")))
    items = []
    box = dict(kind="box", w=-80.0, n=5.0, e=-40.0, s=-25.0)
    for qid in ("vnp46a1.bigbox.all.ps10", "vnp46a1.bigbox.t30.ps10"):
        items.append(qid)
        for fld in ("geo_d8", "geo_raw"):
            b = copy.deepcopy(cap[qid])
            must = b["body"]["query"]["bool"]["filter"][0]["bool"]["must"]
            hit = [j for j, m in enumerate(must) if "mbr-north-doc-values" in json.dumps(m)]
            assert len(hit) == 1, hit
            must[hit[0]] = geo_cond(box, fld)
            assert "cmr_spatial" not in json.dumps(b)
            nid = qid.replace(".ps10", f".{fld}.ps10")
            cap[nid] = b
            items.append(nid)
    items.append("vnp46a1.none.all.ps10")
    json.dump(cap, open(os.path.join(OUT, "t3a-requests-on.json"), "w"))
    plan = {"switch": "on", "captured": ["t3a-requests-on.json"],
            "items": [dict(id=q, mode="direct", index=NAME, states=["cold"], samples=2, attribute=True)
                      for q in items]}
    p = os.path.join(HERE, "plans", "t8-cold.json")
    json.dump(plan, open(p, "w"), indent=1)
    print(p, items)


def usage():
    st_, r = http("POST", f"/{NAME}/_disk_usage?run_expensive_tasks=true")
    assert st_ == 200, r
    json.dump(r, open(os.path.join(OUT, "disk-usage.json"), "w"))
    flds = r[NAME]["fields"]
    tot = r[NAME]["store_size_in_bytes"]
    print("store", tot)
    for k in sorted(flds, key=lambda k: -flds[k]["total_in_bytes"])[:12]:
        print(k, flds[k]["total_in_bytes"], {a: b for a, b in flds[k].items() if a.endswith("_in_bytes") and b})


def delete():
    print(http("DELETE", f"/{NAME}"), http("DELETE", f"/_ingest/pipeline/{PIPE}"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "diff", "requests", "usage", "delete"])
    globals()[ap.parse_args().cmd]()
