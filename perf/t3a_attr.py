#!/usr/bin/env python3
"""Task 3a: map page-cache residency deltas to Lucene file types and fields.

Inputs
  layout   output of tools/Layout.java for every shard of an index (one JSON line per segment)
  before / after   output of tools/Resident.java (resident page runs per file)

A page that is resident after a query and was not before was read from disk by the query (or by
read-ahead triggered by it). Every such page is attributed to the byte ranges it overlaps:
  - an exact per-field range from the layout (doc values entries, points index, terms FST), or
  - a per-field region whose end is the next field's start in the same inner file (points data,
    terms blocks, postings), or
  - otherwise the inner file of the compound file it falls in (".fdt", "_Lucene90_0.dvm", ...),
  - otherwise the compound file's own header/footer ("cfs-other") or a non-segment file.
"""
import bisect, collections, json, os, re

PAGE = 4096

# inner-file extension -> file type group
GROUPS = [
    (r"\.dvd$", "doc values"), (r"\.dvm$", "metadata"),
    (r"\.kdd$", "points data"), (r"\.kdi$", "points index"), (r"\.kdm$", "metadata"),
    (r"\.tim$", "terms dictionary"), (r"\.tip$", "terms index"), (r"\.tmd$", "metadata"),
    (r"\.doc$", "postings"), (r"\.pos$", "postings"), (r"\.pay$", "postings"), (r"\.psm$", "metadata"),
    (r"\.fdt$", "stored fields"), (r"\.fdx$", "stored fields index"), (r"\.fdm$", "metadata"),
    (r"\.nvd$", "norms"), (r"\.nvm$", "metadata"),
    (r"\.bfi$", "bloom filter (_id)"), (r"\.bfm$", "metadata"),
    (r"\.fnm$", "metadata"), (r"\.si$", "metadata"), (r"\.cfe$", "metadata"),
    (r"\.liv$", "live docs"), (r"\.vec|\.vem|\.vex", "vectors"),
]


def group_of(name):
    for pat, g in GROUPS:
        if re.search(pat, name):
            return g
    return "other"


def read_resident(path):
    """file -> sorted list of (first_page, last_page) runs."""
    out = {}
    with open(path) as f:
        for line in f:
            if line.startswith("#"):
                if line.startswith("#pagesize"):
                    assert int(line.split()[1]) == PAGE, line
                continue
            parts = line.rstrip("\n").split("\t")
            runs = []
            if len(parts) > 2 and parts[2] and parts[2] != "ERR":
                for r in parts[2].split(","):
                    a, b = r.split("-")
                    runs.append((int(a), int(b)))
            out[parts[0]] = (int(parts[1]), runs)
    return out


def pages(runs):
    s = set()
    for a, b in runs:
        s.update(range(a, b + 1))
    return s


def new_pages(before, after):
    """file -> sorted list of pages resident after and not before."""
    out = {}
    for f, (size, runs) in after.items():
        p = pages(runs) - pages(before.get(f, (0, []))[1])
        if p:
            out[f] = sorted(p)
    return out


class IndexLayout:
    """Per compound file: its inner files and, inside them, non-overlapping field intervals."""

    def __init__(self, layout_path):
        self.files = {}
        for line in open(layout_path):
            seg = json.loads(line)
            if not seg["compound"]:
                # Task 7: a non-compound segment has one file per Lucene file type. Its pages are
                # attributed by file type only (see attribute()), not by field.
                continue
            cfs = os.path.join(seg["dir"], seg["seg"] + ".cfs")
            inner = sorted((v[0], v[0] + v[1], k) for k, v in seg["inner"].items())
            inner_starts = [x[0] for x in inner]
            ivs = [(s, e, field, kind) for s, e, field, kind in seg["ranges"] if e > s]
            # region starts -> regions that end at the next start in the same inner file
            by_inner = collections.defaultdict(list)
            for s, field, kind in seg["starts"]:
                i = bisect.bisect_right(inner_starts, s) - 1
                if i >= 0 and s < inner[i][1]:
                    by_inner[i].append((s, field, kind))
            for i, lst in by_inner.items():
                lst.sort()
                for j, (s, field, kind) in enumerate(lst):
                    e = lst[j + 1][0] if j + 1 < len(lst) else inner[i][1] - 16   # codec footer
                    if e > s:
                        ivs.append((s, e, field, kind + "~"))   # "~" = end inferred
            # exact ranges win over inferred regions where they overlap
            ivs.sort(key=lambda x: (x[0], x[3].endswith("~")))
            clean = []
            for s, e, field, kind in ivs:
                if clean and s < clean[-1][1]:
                    ps, pe, pf, pk = clean[-1]
                    if pk.endswith("~") and not kind.endswith("~"):
                        clean[-1] = (ps, s, pf, pk)
                        if s <= ps:
                            clean.pop()
                        if pe > e:   # inferred region continues after the exact range
                            clean.append((s, e, field, kind))
                            clean.append((e, pe, pf, pk))
                            continue
                    elif e > clean[-1][1]:
                        s = clean[-1][1]
                    else:
                        continue
                clean.append((s, e, field, kind))
            clean.sort()
            self.files[cfs] = (inner_starts, inner, [x[0] for x in clean], clean)

    def _attr_range(self, f, a, b, c):
        inner_starts, inner, cstarts, clean = self.files[f]
        covered = 0
        i = max(0, bisect.bisect_right(inner_starts, a) - 1)
        while i < len(inner) and inner[i][0] < b:
            s, e, name = inner[i]
            x, y = max(a, s), min(b, e)
            i += 1
            if y <= x:
                continue
            g = group_of(name)
            done = 0
            k = max(0, bisect.bisect_right(cstarts, x) - 1)
            while k < len(clean) and clean[k][0] < y:
                cs, ce, field, kind = clean[k]
                ov = min(y, ce) - max(x, cs)
                if ov > 0:
                    c[(g, field, kind)] += ov
                    done += ov
                k += 1
            if y - x - done > 0:
                c[(g, "", name)] += y - x - done
            covered += y - x
        if b - a - covered > 0:
            c[("cfs header/footer", "", "cfs-other")] += b - a - covered

    def attribute(self, newp):
        """newp: file -> pages. Returns Counter{(group, field, kind): bytes}."""
        c = collections.Counter()
        for f, plist in newp.items():
            if f in self.files:
                # merge consecutive pages into runs for speed
                run = None
                for p in plist:
                    if run and p == run[1] + 1:
                        run[1] = p
                    else:
                        if run:
                            self._attr_range(f, run[0] * PAGE, (run[1] + 1) * PAGE, c)
                        run = [p, p]
                if run:
                    self._attr_range(f, run[0] * PAGE, (run[1] + 1) * PAGE, c)
            else:
                name = os.path.basename(f)
                g = ("segment file outside layout" if re.match(r"_\w+\.(cfs|cfe|si)$", name)
                     else group_of(name) if group_of(name) != "other"   # non-compound segment file
                     else "translog/state/other")
                c[(g, "", name)] += len(plist) * PAGE
        return c


FIELD_CLASSES = [
    (r"^ords-bin$", "ords-bin (script column)"),
    (r"^(mbr|lr)-", "mbr/lr rectangle fields"),
    (r"^(start|end)-date", "temporal fields"),
    (r"^collection-concept-id", "collection-concept-id"),
    (r"^(provider-id|concept-seq-id)", "sort keys (provider-id, concept-seq-id)"),
    (r"^_id$", "_id"),
    (r"^(_seq_no|_primary_term|_version)$", "_seq_no/_primary_term/_version"),
]


def field_class(group, field, kind):
    if group == "stored fields":
        return "stored fields (_source, _id, ords, ords-info)"
    if group == "stored fields index":
        return "stored fields index"
    for pat, name in FIELD_CLASSES:
        if field and re.search(pat, field):
            return name
    if field:
        return "other named fields"
    return "unattributed to a field (" + group + ")"


def summarize(c):
    by_group = collections.Counter()
    by_class = collections.Counter()
    by_field = collections.Counter()
    for (g, field, kind), b in c.items():
        by_group[g] += b
        by_class[field_class(g, field, kind)] += b
        if field:
            by_field[f"{field} [{kind.rstrip('~')}]"] += b
    full = collections.Counter()
    for (g, field, kind), b in c.items():
        full[f"{g}|{field}|{kind}"] += b
    return dict(total=sum(c.values()), by_group=dict(by_group.most_common()),
                by_class=dict(by_class.most_common()),
                top_fields=dict(by_field.most_common(25)),
                full=dict(full.most_common()))
