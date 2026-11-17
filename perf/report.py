#!/usr/bin/env python3
"""Turn results/<label>.jsonl (+ <label>.candidates.json) into markdown tables.

usage: report.py <label> [<label> ...]
For each label prints one table per collection: per query the hits, MBR candidates, script
candidates, and CMR-Took / Elasticsearch took as median [min-max] for cold and warm samples,
plus the per-script-candidate cost (Elasticsearch took of the page_size 0 query minus the
took of the same query's temporal-only/collection-only control, divided by script candidates).
"""
import json, os, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__))


def load(label):
    rows = [json.loads(l) for l in open(os.path.join(HERE, "results", f"{label}.jsonl"))]
    p = os.path.join(HERE, "results", f"{label}.candidates.json")
    cand = json.load(open(p)) if os.path.exists(p) else {"queries": {}}
    return rows, cand


def spread(vals):
    if not vals:
        return ""
    if len(vals) == 1:
        return f"{vals[0]:,}"
    return f"{round(statistics.median(vals)):,} [{min(vals):,}-{max(vals):,}]"


def agg(rows):
    """(id, phase) -> dict of lists"""
    out = {}
    for r in rows:
        d = out.setdefault((r["id"], r["phase"]), dict(cmr=[], es=[], hits=set(), to=0))
        d["cmr"].append(r["cmr_took"])
        if "es_took" in r:
            d["es"].append(r["es_took"])
        d["hits"].add(r["hits"])
        d["to"] += bool(r.get("timed_out"))
    return out


def table(label):
    rows, cand = load(label)
    a = agg(rows)
    cq = cand["queries"]
    ids = []
    for r in rows:
        if r["id"] not in ids:
            ids.append(r["id"])
    colls = []
    for i in ids:
        c = i.split(".")[0]
        if c not in colls:
            colls.append(c)
    print(f"\n### {label}\n")
    if cand.get("indices"):
        idx = ", ".join(f"`{x['index']}` {int(x['docs.count']):,} Lucene docs, "
                        f"{int(x['store.size'])/1e9:.1f} GB, {x['pri']} shards, "
                        f"{cand.get('segments', {}).get(x['index'], '?')} segments"
                        for x in cand["indices"] if int(x["docs.count"]) > 10)
        print(f"Indexes: {idx}\n")
    for c in colls:
        print(f"\n**{c}**\n")
        print("| Query | page | Hits | MBR cand. | LR accepted | Script cand. | "
              "Cold CMR-Took ms | Cold ES took ms | Warm CMR-Took ms | Warm ES took ms |")
        print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for i in [x for x in ids if x.startswith(c + ".")]:
            _, shape, temporal, ps = i.split(".")
            k = cq.get(i.rsplit(".", 1)[0] + ".ps0", {})
            cold, warm = a.get((i, "cold"), {}), a.get((i, "warm"), {})
            hits = "/".join(f"{h:,}" for h in sorted((cold.get("hits") or set()) | (warm.get("hits") or set())))
            to = (cold.get("to", 0) + warm.get("to", 0))
            f = lambda key: f"{k[key]:,}" if key in k else ""
            print(f"| {shape}{' + 30 d' if temporal == 't30' else ''} | {ps[2:]} | {hits}"
                  f"{' (timed out x%d)' % to if to else ''} | {f('mbr_candidates')} | "
                  f"{f('lr_accepted')} | {f('script_candidates')} | {spread(cold.get('cmr', []))} | "
                  f"{spread(cold.get('es', []))} | {spread(warm.get('cmr', []))} | "
                  f"{spread(warm.get('es', []))} |")
    # per-candidate cost
    print("\n**Per script-candidate cost** (ES took of the page_size 0 query minus the "
          "collection-only control of the same phase, divided by script candidates; queries with at least "
          "1,000 script candidates)\n")
    print("| Query | Script cand. | Cold ES ms (median) | Cold µs/candidate | Warm ES ms (median) | "
          "Warm µs/candidate |")
    print("|---|---:|---:|---:|---:|---:|")
    for i in ids:
        if not i.endswith(".ps0"):
            continue
        k = cq.get(i, {})
        n = k.get("script_candidates", 0)
        if n < 1000:
            continue
        c, shape, temporal, _ = i.split(".")
        ctl = f"{c}.none.{temporal}.ps0"
        cells = []
        for phase in ("cold", "warm"):
            es = a.get((i, phase), {}).get("es", [])
            # control of the same phase (cold control exists for the untimed-filter case)
            base = a.get((ctl, phase), {}).get("es") or a.get((ctl, "warm"), {}).get("es", [0])
            if es:
                m = statistics.median(es)
                cells += [f"{round(m):,}", f"{(m - statistics.median(base)) * 1000 / n:,.0f}"]
            else:
                cells += ["", ""]
        print(f"| {c} {shape}{' + 30 d' if temporal == 't30' else ''} | {n:,} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    for lab in sys.argv[1:]:
        table(lab)
