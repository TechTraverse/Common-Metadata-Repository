#!/usr/bin/env python3
"""Task 3a, input to the 3b decision: how many script candidates a 'rectangle inside the
search box' accept would leave (counts only, no timing).

For each box query (switch-on request body from results/t3a-requests-on.json):
  mbr_candidates      documents passing the rectangle (MBR) filter
  lr_accepted         ... of which the interior-rectangle (LR) shortcut accepts
  script_candidates   ... the rest, sent to the cmr_spatial script today
  inside_box          ... script candidates whose MBR lies inside the search box
  left_for_script     script candidates whose MBR does not lie inside the box (3b would still
                      send these to the script)
Only boxes that do not cross the antimeridian are handled (all of this task's boxes).
Writes results/t3a-3b-estimate.json.
"""
import copy, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "bin"))
import bench   # noqa: E402

BOXES = {"vnp46a1.bigbox.all.ps0": (-80, -25, -40, 5), "mod09ga.bigbox.all.ps0": (-10, 35, 30, 65),
         "s1bursts.bigbox.all.ps0": (-125, 25, -85, 55), "vnp46a1.bigbox.t30.ps0": (-80, -25, -40, 5)}


def inside(w, s, e, n):
    return {"bool": {"must": [
        {"term": {"mbr-crosses-antimeridian": False}},
        {"range": {"mbr-west-doc-values": {"gte": w}}}, {"range": {"mbr-east-doc-values": {"lte": e}}},
        {"range": {"mbr-south-doc-values": {"gte": s}}}, {"range": {"mbr-north-doc-values": {"lte": n}}}]}}


def main():
    cap = json.load(open(os.path.join(HERE, "results", "t3a-requests-on.json")))
    out = {}
    for qid, (w, s, e, n) in BOXES.items():
        index, query = cap[qid]["index"], cap[qid]["body"]["query"]
        cnt = lambda q: bench.es_count(index, q)["hits"]["total"]["value"]
        par, i = bench.find_spatial(query)
        lr = next(x for x in par[i]["bool"]["should"] if "script" not in x)
        rec = dict(hits=cnt(query))
        v = copy.deepcopy(query); p, j = bench.find_spatial(v); p[j] = {"match_all": {}}
        rec["mbr_candidates"] = cnt(v)
        v = copy.deepcopy(query); p, j = bench.find_spatial(v); p[j] = lr
        rec["lr_accepted"] = cnt(v)
        v = copy.deepcopy(query); p, j = bench.find_spatial(v); p[j] = {"bool": {"must_not": [lr]}}
        rec["script_candidates"] = cnt(v)
        v = copy.deepcopy(query); p, j = bench.find_spatial(v)
        p[j] = {"bool": {"must_not": [lr], "must": [inside(w, s, e, n)]}}
        rec["inside_box"] = cnt(v)
        rec["left_for_script"] = rec["script_candidates"] - rec["inside_box"]
        out[qid] = rec
        print(qid, json.dumps(rec), flush=True)
    json.dump(out, open(os.path.join(HERE, "results", "t3a-3b-estimate.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
