#!/usr/bin/env python3
"""Turn harvested production granules into records the local CMR accepts at ingest.

Input : data/harvest/<concept-id>.granules.jsonl   (production umm_json items, untouched)
Output: data/real/<concept-id>.jsonl               (same items, two local fixes applied)

Local fixes (both only remove fields; geometry, time, identifiers, attributes are untouched):
 1. Projects entries with ShortName "Not provided" are removed. They are an artefact of
    production translating native ECHO10 to UMM-G on output; ingest validation rejects them
    because the parent collection has no such project.
 2. RelatedUrls[].Format is removed. dev-system validates it against its bundled, older keyword
    list, which rejects values production accepts.
Then a sample (every --every-th record) is validated through the local ingest validate
endpoint and the result is printed. Records are not dropped.
"""
import argparse, collections, json, os, re, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))


def fix(umm):
    if "Projects" in umm:
        umm["Projects"] = [p for p in umm["Projects"] if p.get("ShortName") != "Not provided"]
        if not umm["Projects"]:
            del umm["Projects"]
    for ru in umm.get("RelatedUrls", []):
        ru.pop("Format", None)
    return umm


def validate(prov, umm):
    ver = umm["MetadataSpecification"]["Version"]
    req = urllib.request.Request(
        f"http://localhost:3002/providers/{prov}/validate/granule/"
        + urllib.request.quote(umm["GranuleUR"], safe=""),
        data=json.dumps(umm).encode(), method="POST",
        headers={"Content-Type": f"application/vnd.nasa.cmr.umm+json;version={ver}",
                 "Authorization": "mock-echo-system-token", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, ""
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=25)
    a = ap.parse_args()
    os.makedirs(os.path.join(HERE, "data", "real"), exist_ok=True)
    colls = [cp for cp in re.findall(r':concept-id "([^"]+)" :provider "([^"]+)"',
                                     open(os.path.join(HERE, "collections.edn")).read())
             if os.path.exists(os.path.join(HERE, "data", "harvest", f"{cp[0]}.granules.jsonl"))]
    for cid, prov in colls:
        n = ok = checked = 0
        errs = collections.Counter()
        with open(os.path.join(HERE, "data", "harvest", f"{cid}.granules.jsonl")) as f, \
             open(os.path.join(HERE, "data", "real", f"{cid}.jsonl"), "w") as out:
            for line in f:
                item = json.loads(line)
                item["umm"] = fix(item["umm"])
                out.write(json.dumps(item, separators=(",", ":")) + "\n")
                if n % a.every == 0:
                    st, body = validate(prov, item["umm"])
                    checked += 1
                    ok += st == 200
                    if st != 200:
                        errs[body] += 1
                n += 1
        print(f"{cid}: {n} records written; validated {checked}, accepted {ok}")
        for k, v in errs.most_common(3):
            print("   ", v, k)


if __name__ == "__main__":
    main()
