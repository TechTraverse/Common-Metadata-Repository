#!/usr/bin/env python3
"""Does the number of candidates reaching the script explain the time?

usage: analyze.py <label> [<label> ...]
For the page_size 0 queries of each label (so no fetch cost), fits by least squares
    ES took (ms) = a + b * script_candidates + c * hits
separately for cold and warm medians, and prints a, b (as microseconds per script candidate),
c (microseconds per hit), R^2, and R^2 of the two single-variable fits. page_size 0 cold
samples exist only where the run took them (by default the big box), so the cold fit can also
be run on page_size 10 queries with --ps 10.
"""
import argparse, json, os, statistics
HERE = os.path.dirname(os.path.abspath(__file__))


def solve(A, b):
    n = len(A)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        M[i], M[p] = M[p], M[i]
        if abs(M[i][i]) < 1e-12:
            return None
        for r in range(n):
            if r != i:
                f = M[r][i] / M[i][i]
                M[r] = [x - f * y for x, y in zip(M[r], M[i])]
    return [M[i][n] / M[i][i] for i in range(n)]


def ols(X, y):
    """X rows without intercept. Returns (coefs incl. intercept first, r2)."""
    Xi = [[1.0] + list(r) for r in X]
    k = len(Xi[0])
    A = [[sum(r[i] * r[j] for r in Xi) for j in range(k)] for i in range(k)]
    b = [sum(r[i] * yy for r, yy in zip(Xi, y)) for i in range(k)]
    c = solve(A, b)
    if c is None:
        return None, None
    pred = [sum(ci * xi for ci, xi in zip(c, r)) for r in Xi]
    my = sum(y) / len(y)
    sst = sum((yy - my) ** 2 for yy in y)
    sse = sum((yy - p) ** 2 for yy, p in zip(y, pred))
    return c, (1 - sse / sst if sst else float("nan"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("labels", nargs="+")
    ap.add_argument("--ps", default="0")
    a = ap.parse_args()
    print("| Run | Phase | Queries | Intercept ms | µs per script candidate | µs per hit | R² (both) | "
          "R² (script cand. only) | R² (hits only) |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for label in a.labels:
        rows = [json.loads(l) for l in open(os.path.join(HERE, "results", f"{label}.jsonl"))]
        cand = json.load(open(os.path.join(HERE, "results", f"{label}.candidates.json")))["queries"]
        for phase in ("cold", "warm"):
            pts = []
            for qid in sorted({r["id"] for r in rows if r["id"].endswith(".ps" + a.ps)}):
                es = [r["es_took"] for r in rows if r["id"] == qid and r["phase"] == phase
                      and "es_took" in r]
                k = cand.get(qid.rsplit(".", 1)[0] + ".ps0")
                if es and k and "hits" in k:
                    pts.append((k.get("script_candidates", 0), k["hits"], statistics.median(es)))
            if len(pts) < 5:
                continue
            y = [p[2] for p in pts]
            c, r2 = ols([(p[0], p[1]) for p in pts], y)
            _, r2s = ols([(p[0],) for p in pts], y)
            _, r2h = ols([(p[1],) for p in pts], y)
            if c:
                print(f"| {label} | {phase} | {len(pts)} | {c[0]:.0f} | {c[1]*1000:.1f} | "
                      f"{c[2]*1000:.2f} | {r2:.2f} | {r2s:.2f} | {r2h:.2f} |")


if __name__ == "__main__":
    main()
