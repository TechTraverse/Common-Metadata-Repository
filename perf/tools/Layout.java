// Byte layout of every segment of the given Lucene shard directories, per field, as absolute
// offsets inside the segment's compound file (.cfs). Used to map page-cache residency (from
// Resident.java) to fields. Opens the index read-only with NIOFSDirectory, using the Lucene and
// Elasticsearch jars of the Elasticsearch image, and reads private offsets by reflection.
//
// Output, one JSON object per segment:
//   {"dir":..., "seg":"_a6", "maxDoc":n, "compound":true,
//    "inner": {"_Lucene90_0.dvd":[off,len], ...},           inner files of the .cfs
//    "ranges": [[start,end,field,kind], ...],                exact byte ranges
//    "starts": [[start,field,kind], ...]}                    start of a field's region in a file
//                                                            whose end is the next start (or the
//                                                            inner file's end), filled in later
// Offsets are absolute positions in the .cfs (or in the plain file for non-compound segments).
import org.apache.lucene.index.*;
import org.apache.lucene.store.*;
import org.apache.lucene.codecs.*;
import org.apache.lucene.util.BytesRef;
import java.lang.reflect.*;
import java.nio.file.*;
import java.util.*;

public class Layout {
  static Object get(Object o, String name) throws Exception {
    for (Class<?> c = o.getClass(); c != null; c = c.getSuperclass()) {
      try {
        Field f = c.getDeclaredField(name);
        f.setAccessible(true);
        return f.get(o);
      } catch (NoSuchFieldException e) { /* up */ }
    }
    throw new NoSuchFieldException(o.getClass() + "." + name);
  }

  static Object tryGet(Object o, String name) {
    try { return get(o, name); } catch (Exception e) { return null; }
  }

  /** Absolute offset of an IndexInput slice in its underlying file (NIOFS inputs only). */
  static long off(Object in) throws Exception {
    return (Long) get(in, "off");
  }

  static String q(String s) { return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\""; }

  static List<String> ranges = new ArrayList<>(), starts = new ArrayList<>();

  static void range(long s, long e, String field, String kind) {
    if (s >= 0 && e > s) ranges.add("[" + s + "," + e + "," + q(field) + "," + q(kind) + "]");
  }

  static void start(long s, String field, String kind) {
    if (s >= 0) starts.add("[" + s + "," + q(field) + "," + q(kind) + "]");
  }

  /** Collect every xxxOffset/xxxLength pair in a doc-values entry, recursing into nested entries. */
  static void dvEntry(Object e, long base, String field, String kind, int depth) throws Exception {
    if (e == null || depth > 3) return;
    for (Class<?> c = e.getClass(); c != null && c != Object.class; c = c.getSuperclass()) {
      for (Field f : c.getDeclaredFields()) {
        if (Modifier.isStatic(f.getModifiers())) continue;
        f.setAccessible(true);
        String n = f.getName();
        if (f.getType() == long.class && n.endsWith("Offset")) {
          String ln = n.substring(0, n.length() - 6) + "Length";
          Object lv = tryGet(e, ln);
          if (lv instanceof Long) {
            long o = f.getLong(e), l = (Long) lv;
            range(base + o, base + o + l, field, kind + "." + n.substring(0, n.length() - 6));
          }
        } else if (!f.getType().isPrimitive() && f.getType().getName().contains("DocValuesProducer$")) {
          dvEntry(f.get(e), base, field, kind + "." + n, depth + 1);
        }
      }
    }
  }

  static void findDvProducers(Object o, Set<Object> seen, List<Object> out, int depth) throws Exception {
    if (o == null || depth > 4 || !seen.add(o)) return;
    String cn = o.getClass().getName();
    if (o instanceof DocValuesProducer && tryGet(o, "data") instanceof IndexInput
        && tryGet(o, "numerics") != null) {
      out.add(o);
      return;
    }
    if (o instanceof Map) {
      for (Object v : ((Map<?, ?>) o).values()) findDvProducers(v, seen, out, depth + 1);
      return;
    }
    if (!(o instanceof DocValuesProducer)) return;
    for (Class<?> c = o.getClass(); c != null && c != Object.class; c = c.getSuperclass()) {
      for (Field f : c.getDeclaredFields()) {
        if (Modifier.isStatic(f.getModifiers()) || f.getType().isPrimitive()) continue;
        f.setAccessible(true);
        findDvProducers(f.get(o), seen, out, depth + 1);
      }
    }
  }

  /** Iterate a Lucene-internal hppc IntObjectHashMap: returns key -> value. */
  static Map<Integer, Object> intMap(Object m) throws Exception {
    int[] keys = (int[]) get(m, "keys");
    Object[] values = (Object[]) get(m, "values");
    Map<Integer, Object> out = new TreeMap<>();
    for (int i = 0; i < values.length; i++) if (values[i] != null) out.put(keys[i], values[i]);
    return out;
  }

  public static void main(String[] args) throws Exception {
    for (String d : args) {
      try (Directory dir = new NIOFSDirectory(Paths.get(d));
           DirectoryReader r = DirectoryReader.open(dir)) {
        for (LeafReaderContext ctx : r.leaves()) {
          ranges.clear(); starts.clear();
          SegmentReader sr = (SegmentReader) ctx.reader();
          String seg = sr.getSegmentInfo().info.name;
          FieldInfos fis = sr.getFieldInfos();
          StringBuilder inner = new StringBuilder();
          Object core = get(sr, "core");
          Object cfs = get(core, "cfsReader");
          boolean compound = cfs != null;
          if (compound) {
            Map<?, ?> entries = (Map<?, ?>) get(cfs, "entries");
            for (Map.Entry<?, ?> en : new TreeMap<>(entries).entrySet()) {
              if (inner.length() > 0) inner.append(',');
              inner.append(q((String) en.getKey())).append(":[")
                   .append(get(en.getValue(), "offset")).append(',')
                   .append(get(en.getValue(), "length")).append(']');
            }
          }
          // ---- doc values: exact ranges per field
          List<Object> prods = new ArrayList<>();
          findDvProducers(sr.getDocValuesReader(), Collections.newSetFromMap(new IdentityHashMap<>()), prods, 0);
          for (Object p : prods) {
            long base = off(get(p, "data"));
            for (String mapName : new String[] {"numerics", "binaries", "sorted", "sortedSets", "sortedNumerics"}) {
              Object m = tryGet(p, mapName);
              if (!(m instanceof Map)) continue;
              for (Map.Entry<?, ?> en : ((Map<?, ?>) m).entrySet()) {
                dvEntry(en.getValue(), base, (String) en.getKey(), "dv." + mapName, 0);
              }
            }
          }
          // ---- points: exact index range; data region start (end = next start)
          PointsReader pr = sr.getPointsReader();
          if (pr != null && tryGet(pr, "readers") != null) {
            for (Map.Entry<Integer, Object> en : intMap(get(pr, "readers")).entrySet()) {
              String field = fis.fieldInfo(en.getKey()).name;
              Object bkd = en.getValue();
              long dataBase = off(get(bkd, "in"));
              start(dataBase + (Long) get(bkd, "minLeafBlockFP"), field, "points.kdd");
              long ib = off(get(bkd, "indexIn"));
              long is = (Long) get(bkd, "indexStartPointer");
              int nb = (Integer) get(bkd, "numIndexBytes");
              range(ib + is, ib + is + nb, field, "points.kdi");
            }
          }
          // ---- postings: start of each field's region in .tim/.doc/.pos, exact FST range in .tip
          FieldsProducer fp = sr.getPostingsReader();
          Object formats = tryGet(fp, "formats");
          List<Object> trs = new ArrayList<>();
          if (formats instanceof Map) trs.addAll(((Map<?, ?>) formats).values()); else trs.add(fp);
          for (Object tr : trs) {
            Object fm = tryGet(tr, "fieldMap");
            if (fm == null) continue;
            long timBase = off(get(tr, "termsIn"));
            Object pread = get(tr, "postingsReader");
            Object docIn = tryGet(pread, "docIn"), posIn = tryGet(pread, "posIn");
            long docBase = docIn != null ? off(docIn) : -1, posBase = posIn != null ? off(posIn) : -1;
            for (Object frObj : intMap(fm).values()) {
              Terms fr = (Terms) frObj;
              String field = ((FieldInfo) get(fr, "fieldInfo")).name;
              Object fst = get(fr, "index");
              Object store = fst == null ? null : tryGet(fst, "fstReader");
              if (store != null && tryGet(store, "in") != null) {
                long b = off(get(store, "in"));
                long o = (Long) get(store, "offset"), n = (Long) get(store, "numBytes");
                range(b + o, b + o + n, field, "terms.tip");
              }
              TermsEnum te = fr.iterator();
              if (te.next() != null) {
                TermState ts = te.termState();
                Object bfp = tryGet(ts, "blockFilePointer");
                if (bfp != null) start(timBase + (Long) bfp, field, "terms.tim");
                Object dfp = tryGet(ts, "docStartFP");
                if (dfp != null && docBase >= 0) start(docBase + (Long) dfp, field, "postings.doc");
                Object pfp = tryGet(ts, "posStartFP");
                if (pfp != null && posBase >= 0 && fr.hasPositions()) start(posBase + (Long) pfp, field, "postings.pos");
              }
            }
          }
          System.out.println("{\"dir\":" + q(d) + ",\"seg\":" + q(seg) + ",\"maxDoc\":" + sr.maxDoc()
              + ",\"compound\":" + compound + ",\"inner\":{" + inner + "},\"ranges\":["
              + String.join(",", ranges) + "],\"starts\":[" + String.join(",", starts) + "]}");
        }
      }
    }
  }
}
