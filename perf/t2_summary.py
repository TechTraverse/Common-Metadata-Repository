#!/usr/bin/env python3
"""Old (switch off) against new (switch on) tables for Task 2.

usage: t2_summary.py [config ...]   configs default: t2-plain t2-ra128-3000
Reads results/<config>-off.jsonl and -on.jsonl, and results/t2-full-off.candidates.json for
script-candidate counts. Prints CMR-Took median [min-max] cold and warm, disk reads and MB,
and per-candidate cost (query minus the collection-only control, divided by candidates).
"""
import json, os, statistics, sys
HERE = os.path.dirname(os.path.abspath(__file__))
R = lambda f: os.path.join(HERE, "results", f)
cand = json.load(open(R("t2-full-off.candidates.json")))["queries"]


def load(label):
    return [json.loads(x) for x in open(R(f"{label}.jsonl"))]


def vals(rows, q, ph, k):
    return [r[k] for r in rows if r["id"] == q and r["phase"] == ph and k in r]


def cell(rows, q, ph, k="cmr_took"):
    v = vals(rows, q, ph, k)
    return f"{round(statistics.median(v)):,} [{min(v):,}-{max(v):,}]" if v else ""


def med(rows, q, ph, k):
    return statistics.median(vals(rows, q, ph, k))


QS = [f"{c}.{s}.ps10" for c in ("vnp46a1", "mod09ga", "s1bursts")
      for s in ("bigbox.all", "bigbox.t30", "point.all", "none.all")]

for cfg in sys.argv[1:] or ["t2-plain", "t2-ra128-3000"]:
    off, on = load(cfg + "-off"), load(cfg + "-on")
    print(f"\n## {cfg}\n")
    print("| Query | Script cand. | Cold old | Cold new | Warm old | Warm new | Reads old | Reads new | MB old | MB new |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for q in QS:
        n = cand[q.rsplit(".", 1)[0] + ".ps0"].get("script_candidates", "")
        print(f"| {q} | {n} | {cell(off, q, 'cold')} | {cell(on, q, 'cold')} | {cell(off, q, 'warm')} | "
              f"{cell(on, q, 'warm')} | {round(med(off, q, 'cold', 'read_ops')):,} | "
              f"{round(med(on, q, 'cold', 'read_ops')):,} | {round(med(off, q, 'cold', 'read_bytes') / 1e6):,} | "
              f"{round(med(on, q, 'cold', 'read_bytes') / 1e6):,} |")
    print("\n| Query | Script cand. | Cold µs old | new | Warm µs old | new | Reads/cand. old | new |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for q in QS:
        n = cand[q.rsplit(".", 1)[0] + ".ps0"].get("script_candidates", 0)
        if n < 1000:
            continue
        ctl = q.split(".")[0] + ".none.all.ps10"
        d = lambda rows, ph, k="es_took": med(rows, q, ph, k) - med(rows, ctl, ph, k)
        print(f"| {q} | {n:,} | {d(off, 'cold') * 1000 / n:.0f} | {d(on, 'cold') * 1000 / n:.0f} | "
              f"{d(off, 'warm') * 1000 / n:.1f} | {d(on, 'warm') * 1000 / n:.1f} | "
              f"{d(off, 'cold', 'read_ops') / n:.2f} | {d(on, 'cold', 'read_ops') / n:.2f} |")
