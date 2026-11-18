#!/usr/bin/env python3
"""Task 3a tables from the raw result files (results/t3a-*.jsonl). Prints Markdown.

Roles: every attributed byte is classed by the role its field plays in that query's request
body (results/t3a-requests-*.json), first match wins:
  script column     ords-bin, when the request runs the cmr_spatial script with doc values
  rectangle filters mbr-*/lr-* fields the request filters on
  temporal filter   start/end-date fields the request filters on
  collection term   the collection-concept-id field the request filters on
  sort keys         the request's sort fields
  fetch             stored fields (_source, _id) and _version, when size > 0
  read-ahead into unused fields   bytes of fields (or stored fields) the request does not use:
                    the kernel read them because they sit next to bytes that were used
  metadata/headers  per-segment metadata, codec headers and footers, unattributed term blocks
"""
import collections, json, os, re, statistics as st, sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = os.path.join(HERE, "results")
ROLES = ["script column (ords-bin)", "rectangle filters (mbr/lr)", "temporal filter",
         "collection term", "sort keys", "fetch (stored fields, _version)",
         "read-ahead into unused fields", "metadata/headers"]


def load(label):
    p = os.path.join(R, f"{label}.jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def fields_of(body):
    """(filter fields, sort fields, uses script with doc values, size)."""
    filt, script = set(), False

    def walk(n):
        nonlocal script
        if isinstance(n, dict):
            for k, v in n.items():
                if k in ("term", "range", "terms", "prefix", "wildcard") and isinstance(v, dict):
                    filt.update(v.keys())
                elif k == "exists" and isinstance(v, dict):
                    filt.add(v["field"])
                elif k == "script" and isinstance(v, dict) and v.get("lang") == "cmr_spatial":
                    script = script or v.get("params", {}).get("ords-source") == "doc-values"
                walk(v)
        elif isinstance(n, list):
            for x in n:
                walk(x)
    walk(body["query"])
    sort = {list(s)[0] for s in body.get("sort", [])}
    return filt, sort, script, body.get("size", 10)


def role(key, req):
    g, field, kind = key.split("|", 2)
    filt, sort, script, size = req
    if field == "ords-bin" and script:
        return ROLES[0]
    if field and field in filt:
        if re.match(r"(mbr|lr)-", field):
            return ROLES[1]
        if re.match(r"(start|end)-date", field):
            return ROLES[2]
        if field.startswith("collection-concept-id"):
            return ROLES[3]
        return "other filter fields"
    if field and field in sort:
        return ROLES[4]
    if g in ("stored fields", "stored fields index"):
        return ROLES[5] if size > 0 else ROLES[6]
    if field == "_version" and size > 0:
        return ROLES[5]
    if field:
        return ROLES[6]
    if g in ("doc values", "points data") and kind.endswith((".dvd", ".kdd")):
        return ROLES[6]   # inner-file bytes no field claims (gaps between field regions)
    return ROLES[7]


def roles_of(rec, reqs):
    out = collections.Counter()
    req = reqs[rec["id"]]
    for k, b in rec.get("attr", {}).get("full", {}).items():
        out[role(k, req)] += b
    return out


def med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def mmm(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return "-"
    return f"{st.median(xs):,.0f} [{min(xs):,.0f}-{max(xs):,.0f}]"


def mb(x):
    return "-" if x is None else f"{x / 1e6:,.1f}"


def requests(label):
    d = json.load(open(os.path.join(R, label)))
    return {k: fields_of(v["body"]) for k, v in d.items()}


def main():
    reqs_on = requests("t3a-requests-on.json")
    reqs_off = requests("t3a-requests-off.json")
    main_rows = load("t3a-main")
    q2 = load("t3a-q2")
    q4 = load("t3a-q4")
    ids = []
    for r in main_rows:
        if r["id"] not in ids:
            ids.append(r["id"])

    print("## Per query: time, bytes and roles (through the CMR API, switch on)\n")
    for qid in ids:
        rows = [r for r in main_rows if r["id"] == qid]
        print(f"### {qid}\n")
        print("| State | n | CMR-Took ms | ES took ms | Reads | MB read | Request-cache hits |")
        print("|---|---:|---|---|---|---|---:|")
        for s in ("cold", "swarm", "warm"):
            rs = [r for r in rows if r["state"] == s]
            if not rs:
                continue
            print(f"| {s} | {len(rs)} | {mmm([r['cmr_took'] for r in rs])} | "
                  f"{mmm([r.get('es_took') for r in rs])} | {mmm([r['read_ops'] for r in rs])} | "
                  f"{mmm([r['read_bytes'] / 1e6 for r in rs])} | {sum(r['rc_hit_delta'] for r in rs)} |")
        print()
        print("| Role (median MB) | Cold | Structures warm |")
        print("|---|---:|---:|")
        per = {s: [roles_of(r, reqs_on) for r in rows if r["state"] == s and "attr" in r]
               for s in ("cold", "swarm")}
        for ro in ROLES + ["other filter fields"]:
            c = med([x[ro] for x in per["cold"]]) if per["cold"] else None
            w = med([x[ro] for x in per["swarm"]]) if per["swarm"] else None
            if (c or 0) + (w or 0) > 0:
                print(f"| {ro} | {mb(c)} | {mb(w)} |")
        print()
        cg = collections.Counter()
        for r in rows:
            if r["state"] == "cold" and "attr" in r:
                for g, b in r["attr"]["by_group"].items():
                    cg[g] += b / len(per["cold"])
        print("File types, cold (mean MB): " + "; ".join(f"{g} {b / 1e6:,.1f}" for g, b in cg.most_common()) + "\n")

    print("## Check against cgroup io.stat (every attributed sample)\n")
    print("| Run | Query | State | Samples | io.stat MB (median) | Attributed / io.stat (min-max) | To a file type | To a named field |")
    print("|---|---|---|---:|---:|---|---:|---:|")
    for label, rows in (("t3a-main", main_rows), ("t3a-q2", q2), ("t3a-q4", q4)):
        groups = collections.defaultdict(list)
        for r in rows:
            if "attr" in r and r["read_bytes"] > 0:
                groups[(r["id"] + ("" if r["variant"] == "full" else " " + r["variant"])
                        + ("" if label != "t3a-q4" else " @" + r["index"]), r["state"])].append(r)
        for (q, s), rs in groups.items():
            ratio = [r["attr"]["total"] / r["read_bytes"] for r in rs]
            typed = [1 - sum(b for g, b in r["attr"]["by_group"].items()
                             if g in ("translog/state/other", "segment file outside layout"))
                     / max(1, r["attr"]["total"]) for r in rs]
            named = [sum(b for k, b in r["attr"]["full"].items() if k.split("|")[1]
                         or k.split("|")[0] in ("stored fields", "stored fields index"))
                     / max(1, r["attr"]["total"]) for r in rs]
            print(f"| {label} | {q} | {s} | {len(rs)} | {med([r['read_bytes'] / 1e6 for r in rs]):,.1f} | "
                  f"{min(ratio):.3f}-{max(ratio):.3f} | {min(typed):.1%} | {min(named):.1%} |")
    print()

    if q2:
        print("## Q2: ceiling for 3b/3c (direct replay, full minus no-script)\n")
        print("| Query | State | ES took full | ES took no-script | Ceiling ms | MB full | MB no-script | Ceiling MB | ords-bin MB (attributed) | Hits full / no-script |")
        print("|---|---|---|---|---:|---:|---:|---:|---:|---|")
        for qid in dict.fromkeys(r["id"] for r in q2):
            for s in ("cold", "swarm", "warm"):
                f = [r for r in q2 if r["id"] == qid and r["state"] == s and r["variant"] == "full"]
                n = [r for r in q2 if r["id"] == qid and r["state"] == s and r["variant"] == "noscript"]
                if not f or not n:
                    continue
                tf, tn = med([r["es_took"] for r in f]), med([r["es_took"] for r in n])
                bf, bn = med([r["read_bytes"] for r in f]), med([r["read_bytes"] for r in n])
                ob = med([r["attr"]["full"].get("doc values|ords-bin|dv.binaries.data", 0)
                          + r["attr"]["full"].get("doc values|ords-bin|dv.binaries.docsWithField", 0)
                          + r["attr"]["full"].get("doc values|ords-bin|dv.binaries.addresses", 0)
                          for r in f if "attr" in r])
                print(f"| {qid} | {s} | {mmm([r['es_took'] for r in f])} | {mmm([r['es_took'] for r in n])} | "
                      f"{tf - tn:,.0f} | {mb(bf)} | {mb(bn)} | {mb(bf - bn)} | {mb(ob)} | "
                      f"{f[0]['hits']:,} / {n[0]['hits']:,} |")
        print()

    if q4:
        t1 = [json.loads(l) for l in open(os.path.join(R, "em-ra128-3000.jsonl"))]
        t2 = [json.loads(l) for l in open(os.path.join(R, "t2-ra128-3000-off.jsonl"))]
        print("## Q4: controls by index, cold, switch-off request (median [min-max])\n")
        print("| Query | Index / source | Mode | n | ES took ms | CMR-Took ms | Reads | MB read |")
        print("|---|---|---|---:|---|---|---|---|")
        for qid in dict.fromkeys(r["id"] for r in q4):
            for name, rs, mode in (("Task 1 master index (em-ra128-3000)", [r for r in t1 if r["id"] == qid and r["phase"] == "cold"], "api"),
                                   ("Task 2 branch index (t2-ra128-3000-off)", [r for r in t2 if r["id"] == qid and r["phase"] == "cold"], "api")):
                print(f"| {qid} | {name} | {mode} | {len(rs)} | {mmm([r.get('es_took') for r in rs])} | "
                      f"{mmm([r['cmr_took'] for r in rs])} | {mmm([r['read_ops'] for r in rs])} | "
                      f"{mmm([r['read_bytes'] / 1e6 for r in rs])} |")
            for (idx, mode) in dict.fromkeys((r["index"], r["mode"]) for r in q4 if r["id"] == qid):
                rs = [r for r in q4 if r["id"] == qid and r["index"] == idx and r["mode"] == mode]
                print(f"| {qid} | {idx} | {mode} | {len(rs)} | {mmm([r.get('es_took') for r in rs])} | "
                      f"{mmm([r.get('cmr_took') for r in rs])} | {mmm([r['read_ops'] for r in rs])} | "
                      f"{mmm([r['read_bytes'] / 1e6 for r in rs])} |")
        print()
        print("### Q4: bytes by role, cold, median MB\n")
        idxs = list(dict.fromkeys(r["index"] for r in q4 if r["mode"] == "direct"))
        print("| Query | Role | " + " | ".join(idxs) + " |")
        print("|---|---|" + "---:|" * len(idxs))
        for qid in dict.fromkeys(r["id"] for r in q4):
            for ro in ROLES + ["other filter fields"]:
                vals = []
                for idx in idxs:
                    rs = [roles_of(r, reqs_off)[ro] for r in q4 if r["id"] == qid and r["index"] == idx
                          and r["mode"] == "direct" and "attr" in r]
                    vals.append(med(rs))
                if any(v for v in vals):
                    print(f"| {qid} | {ro} | " + " | ".join(mb(v) for v in vals) + " |")
            # the biggest per-field differences original vs noords
        print()
        print("### Q4: largest per-field differences, original minus t3a_diag_noords, cold, median MB\n")
        for qid in dict.fromkeys(r["id"] for r in q4):
            def fieldmed(idx):
                rs = [r["attr"]["full"] for r in q4 if r["id"] == qid and r["index"] == idx
                      and r["mode"] == "direct" and "attr" in r]
                keys = set().union(*rs) if rs else set()
                return {k: med([x.get(k, 0) for x in rs]) for k in keys}
            a, b = fieldmed("1_c2980666614_laads"), fieldmed("t3a_diag_noords")
            diffs = sorted(((a.get(k, 0) - b.get(k, 0), k) for k in set(a) | set(b)), reverse=True)
            print(f"- {qid}: " + "; ".join(f"{k.split('|')[1] or k.split('|')[2]} [{k.split('|')[0]}] "
                                            f"{d / 1e6:+.1f}" for d, k in diffs[:6] if abs(d) > 2e5))
        print()


if __name__ == "__main__":
    main()
