"""Query set for the spatial baseline.

Shapes per collection: big box (40 x 30 deg), 1-degree box, point, 6-point polygon; each with
and without a 30-day temporal filter; page_size 0 and 10; plus collection-only and
temporal-only controls. Result format is JSON (served from Elasticsearch alone).

Where production measured a collection (VNP46A1, MOD09GA, Sentinel-1 bursts) the geometry is
the one production was asked (ground-truth/05-live-cmr-measurements.md section C.10 and
07-spatial-repeat-probe.md). For the two other collections the same four shapes are used at
locations chosen before any measurement: the CONUS box and Colorado for the ECOSTRESS tiles
(the instrument covers +/-52 deg latitude), the South America box for the GNSS-RO lines.
"""
TEMPORAL = "2020-06-01T00:00:00Z,2020-07-01T00:00:00Z"   # 30 days, inside every collection's range

COLLECTIONS = {
    "vnp46a1": dict(cid="C2980666614-LAADS", prod=True,
                    bigbox="-80,-25,-40,5", box1="-60.5,-10.5,-59.5,-9.5", point="2,48",
                    polygon="-60.5,-10.5,-59.5,-10.5,-59.4,-9.5,-60,-9.25,-60.5,-9.5,-60.5,-10.5"),
    "mod09ga": dict(cid="C2202497474-LPCLOUD", prod=True,
                    bigbox="-10,35,30,65", box1="9.5,49.5,10.5,50.5", point="-120,37",
                    polygon="9.5,49.5,10.5,49.5,10.6,50.5,10,50.75,9.5,50.5,9.5,49.5"),
    "s1bursts": dict(cid="C2709161906-ASF", prod=True,
                     bigbox="-125,25,-85,55", box1="-105.5,39.5,-104.5,40.5", point="140,-25",
                     polygon="-105.5,39.5,-104.5,39.5,-104.4,40.5,-105,40.75,-105.5,40.5,-105.5,39.5",
                     # The harvested burst footprints are 150 clusters, not global coverage, and
                     # none falls in production's Colorado 1-degree box (0 hits locally). These
                     # three repeat the small shapes in the 1-degree cell holding the most
                     # harvested footprints (chosen by footprint count, before any timing).
                     box1_data="37.5,-10.5,38.5,-9.5", point_data="38,-10",
                     polygon_data="37.5,-10.5,38.5,-10.5,38.6,-9.5,38,-9.25,37.5,-9.5,37.5,-10.5"),
    "ecol2t": dict(cid="C2076090826-LPCLOUD", prod=False,
                   bigbox="-125,25,-85,55", box1="-105.5,39.5,-104.5,40.5", point="-120,37",
                   polygon="-105.5,39.5,-104.5,39.5,-104.4,40.5,-105,40.75,-105.5,40.5,-105.5,39.5"),
    "gnssro": dict(cid="C3628339521-GES_DISC", prod=False,
                   bigbox="-80,-25,-40,5", box1="-60.5,-10.5,-59.5,-9.5", point="2,48",
                   polygon="-60.5,-10.5,-59.5,-10.5,-59.4,-9.5,-60,-9.25,-60.5,-9.5,-60.5,-10.5"),
}
WARMUP_CID = "C1000000099-LPCLOUD"

SHAPES = [("bigbox", "bounding_box"), ("box1", "bounding_box"), ("point", "point"),
          ("polygon", "polygon"), ("box1_data", "bounding_box"), ("point_data", "point"),
          ("polygon_data", "polygon")]


def queries(keys=None):
    """Yields dicts: id, coll, shape, temporal(bool), page_size, params (ordered list of pairs)."""
    out = []
    for k, c in COLLECTIONS.items():
        if keys and k not in keys:
            continue
        for shape, param in SHAPES + [("none", None)]:
            if param and shape not in c:
                continue
            for temporal in (False, True):
                for ps in (0, 10):
                    params = [("collection_concept_id", c["cid"])]
                    if param:
                        params.append((param, c[shape]))
                    if temporal:
                        params.append(("temporal[]", TEMPORAL))
                    params.append(("page_size", str(ps)))
                    out.append(dict(id=f"{k}.{shape}.{'t30' if temporal else 'all'}.ps{ps}",
                                    coll=k, shape=shape, temporal=temporal, page_size=ps,
                                    params=params))
    return out


def warmup_queries():
    """Spatial queries against the warm-up collection, to get the Elasticsearch JVM hot (plugin
    classes loaded, script code compiled) before a cold sample. Lines and points have no
    interior rectangle, so every rectangle candidate goes to the script: the two long lines
    send most of the warm-up collection (50,000 granules) through it."""
    geoms = [("line", "-170,-60,170,60"), ("line", "-100,70,100,-70"),
             ("bounding_box", "-10,35,30,65"), ("bounding_box", "9.5,49.5,10.5,50.5"),
             ("point", "-120,37"), ("point", "15,48"), ("point", "100,20"), ("point", "-60,-10"),
             ("polygon", "9.5,49.5,10.5,49.5,10.6,50.5,10,50.75,9.5,50.5,9.5,49.5"),
             ("polygon", "-60.5,-10.5,-59.5,-10.5,-59.4,-9.5,-60,-9.25,-60.5,-9.5,-60.5,-10.5"),
             ("bounding_box", "-125,25,-85,55"), ("bounding_box", "-80,-25,-40,5")]
    return [[("collection_concept_id", WARMUP_CID), g, ("page_size", str(ps))]
            for g in geoms for ps in (0, 10)]
