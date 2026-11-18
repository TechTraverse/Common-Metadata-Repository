#!/usr/bin/env python3
"""Create the providers, guest-read ACLs and collections in the local CMR through its public
APIs (ingest 3002, access-control 3011). Safe to re-run: needed again after every dev-system
restart, because the metadata db is in-memory. Collections keep their production concept ids
(ingest `Concept-Id` header), so the same id always maps to the same granule index.
"""
import json, os, sys, urllib.request, urllib.error, re

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = "mock-echo-system-token"   # dev-system's built-in system token


def call(method, url, body=None, headers=None):
    h = {"Authorization": TOKEN}
    h.update(headers or {})
    data = body.encode() if isinstance(body, str) else body
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def collections():
    txt = open(os.path.join(HERE, "collections.edn")).read()
    out = []
    for entry in txt.split("{:key ")[1:]:
        g = lambda k: (re.search(r':%s "([^"]+)"' % k, entry) or [None, None])[1]
        out.append(dict(concept_id=g("concept-id"), provider=g("provider"),
                        clone_of=g("clone-of"), short_name=g("short-name")))
    return out


def indexed_acls(providers):
    """Number of providers whose catalog-item ACL access control can find (i.e. is indexed)."""
    n = 0
    for prov in providers:
        st, body = call("GET", f"http://localhost:3011/acls?provider={prov}&identity_type=catalog_item")
        n += st == 200 and json.loads(body).get("hits", 0) >= 1
    return n


def main():
    colls = collections()
    acls = {}   # provider -> (concept id, body), for the re-save check at the end
    for prov in sorted({c["provider"] for c in colls}):
        # Modern provider format (the 4-field form in ingest-app/README.md cannot carry a
        # consortium). Consortium EOSDIS is required: ingest only accepts StandardProduct
        # collections from such providers.
        pbody = json.dumps({
            "ProviderId": prov, "cmr-only": True, "small": False,
            "DescriptionOfHolding": "performance test copy",
            "Organizations": [{"Roles": ["ORIGINATOR"], "ShortName": prov,
                               "URLValue": "https://example.gov"}],
            "Administrators": ["admin"],
            "Consortiums": ["EOSDIS"],
            "MetadataSpecification": {"Name": "Provider", "Version": "1.0.0",
                                      "URL": "https://cdn.earthdata.nasa.gov/schemas/provider/v1.0.0"}})
        st, body = call("POST", "http://localhost:3002/providers", pbody,
                        {"Content-Type": "application/json"})
        if st == 409:
            st, body = call("PUT", f"http://localhost:3002/providers/{prov}", pbody,
                            {"Content-Type": "application/json"})
        print("provider", prov, st, body[:120] if st >= 300 else "")
        acl = {"group_permissions": [{"user_type": "guest", "permissions": ["read"]},
                                     {"user_type": "registered", "permissions": ["read"]}],
               "catalog_item_identity": {"name": f"All {prov} holdings", "provider_id": prov,
                                         "collection_applicable": True,
                                         "granule_applicable": True}}
        st, body = call("POST", "http://localhost:3011/acls", json.dumps(acl),
                        {"Content-Type": "application/json"})
        if st == 409:
            # Already in the metadata db. Re-save it so it is re-indexed with a higher version:
            # after start-cmr.sh empties the acls index, Elasticsearch still remembers the
            # deleted documents' versions for a minute and silently drops same-version writes,
            # which leaves guests without read access and every granule search at 0 hits.
            m = re.search(r"\[(ACL\d+-CMR)\]", body)
            if m:
                st, body = call("PUT", f"http://localhost:3011/acls/{m.group(1)}", json.dumps(acl),
                                {"Content-Type": "application/json"})
        print("  acl", st, body[:160])
        m = re.search(r"(ACL\d+-CMR)", body)
        if m:
            acls[prov] = (m.group(1), json.dumps(acl))
    failed = 0
    for c in colls:
        item = json.load(open(os.path.join(HERE, "data", "harvest",
                                           f"{c['clone_of'] or c['concept_id']}.collection.json")))
        umm, meta = item["umm"], item["meta"]
        if c["clone_of"]:   # the JVM warm-up copy
            umm["ShortName"] = c["short_name"]
            umm["EntryTitle"] = umm["EntryTitle"] + " (warm-up copy)"
            umm.pop("DOI", None)
            umm["DOI"] = {"MissingReason": "Not Applicable"}
            meta = dict(meta, **{"native-id": meta["native-id"] + "_warmup"})
        ver = umm["MetadataSpecification"]["Version"]
        native = urllib.request.quote(meta["native-id"], safe="")
        dropped = []
        while True:
            st, body = call("PUT",
                            f"http://localhost:3002/providers/{c['provider']}/collections/{native}",
                            json.dumps(umm),
                            {"Content-Type": f"application/vnd.nasa.cmr.umm+json;version={ver}",
                             "Accept": "application/json",
                             "Concept-Id": c["concept_id"],
                             "Cmr-Validate-Keywords": "false"})
            # dev-system validates RelatedUrls type combinations against its bundled (older)
            # keyword list, which rejects some combinations production accepts. Collection
            # RelatedUrls play no part in granule search, so drop the rejected entries.
            errs = json.loads(body).get("errors", []) if st == 422 else []
            bad = sorted({tuple(e["path"]) for e in errs
                          if isinstance(e, dict) and len(e.get("path", [])) >= 2
                          and e["path"][-2] == "RelatedUrls"}, reverse=True)
            if not bad:
                break
            for path in bad:
                parent = umm
                for k in path[:-2]:
                    parent = parent[k]
                dropped.append(parent["RelatedUrls"].pop(path[-1])["URL"])
                if not parent["RelatedUrls"]:
                    del parent["RelatedUrls"]
        if dropped:
            print("  dropped RelatedUrls rejected by local keyword validation:", len(dropped))
        print("collection", c["concept_id"], umm["ShortName"], st, body[:300])
        failed += st not in (200, 201)
    # make the new ACLs and collections visible to search now rather than at the next job run
    for port in (3003, 3004, 3002, 3011, 3006):
        call("POST", f"http://localhost:{port}/caches/clear-cache")
    call("POST", "http://localhost:9211/_refresh")
    # Access control can silently fail to index the ACLs: after start-cmr.sh empties the acls
    # index, Elasticsearch keeps the deleted documents' versions for 60 s (index.gc_deletes) and
    # drops any write at an equal or lower version. If the previous session left an ACL at
    # revision 2, saves at revisions 1 and 2 are both dropped and guests see 0 granules.
    # So check, and re-save with a higher revision after the tombstones have expired.
    for attempt in range(1, 5):
        n = indexed_acls(acls)
        if n >= len(acls):
            print(f"ACLs indexed: {n}")
            break
        print(f"ACLs indexed: {n} of {len(acls)}; waiting 65 s for Elasticsearch's delete "
              f"tombstones to expire, then re-saving (attempt {attempt})", flush=True)
        import time
        time.sleep(65)
        for prov, (cid, body) in acls.items():
            st, b = call("PUT", f"http://localhost:3011/acls/{cid}", body,
                         {"Content-Type": "application/json"})
            print("  acl", prov, st, b[:120])
        call("POST", "http://localhost:3011/caches/clear-cache")
        call("POST", "http://localhost:3003/caches/clear-cache")
        call("POST", "http://localhost:9211/_refresh")
    else:
        sys.exit("ACLs still not indexed; guest searches will return 0 granules")
    if failed:
        sys.exit(f"{failed} collection(s) were not ingested")


if __name__ == "__main__":
    main()
