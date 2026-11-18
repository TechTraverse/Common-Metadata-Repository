// Page-cache residency of every file under the given directories, via mmap + mincore.
// Reads no file data: mapping a file and asking mincore does not fault pages in, so running
// this between two measurements does not change what the next query finds in the cache.
// Runs in a separate container (data volume mounted read-only), so its own I/O is not charged
// to the Elasticsearch container's cgroup.
//
// Output, one line per regular file:  <path> \t <size> \t <first>-<last>,<first>-<last>,...
// (resident page runs, page indices inclusive). First line: "#pagesize <n>".
import java.lang.foreign.*;
import java.lang.invoke.MethodHandle;
import java.nio.channels.FileChannel;
import java.nio.file.*;
import java.io.*;
import java.util.*;

public class Resident {
  public static void main(String[] args) throws Throwable {
    Linker linker = Linker.nativeLinker();
    SymbolLookup libc = linker.defaultLookup();
    MethodHandle mincore = linker.downcallHandle(libc.find("mincore").orElseThrow(),
        FunctionDescriptor.of(ValueLayout.JAVA_INT, ValueLayout.ADDRESS, ValueLayout.JAVA_LONG,
                              ValueLayout.ADDRESS));
    MethodHandle sysconf = linker.downcallHandle(libc.find("sysconf").orElseThrow(),
        FunctionDescriptor.of(ValueLayout.JAVA_LONG, ValueLayout.JAVA_INT));
    long page = (long) sysconf.invokeExact(30);   // _SC_PAGESIZE
    PrintStream out = new PrintStream(new BufferedOutputStream(System.out, 1 << 20), false);
    out.println("#pagesize " + page);
    List<Path> files = new ArrayList<>();
    for (String a : args) {
      try (var s = Files.walk(Paths.get(a))) {
        s.filter(Files::isRegularFile).forEach(files::add);
      }
    }
    Collections.sort(files);
    for (Path p : files) {
      long size = Files.size(p);
      StringBuilder sb = new StringBuilder();
      if (size > 0) {
        try (Arena arena = Arena.ofConfined();
             FileChannel ch = FileChannel.open(p, StandardOpenOption.READ)) {
          MemorySegment seg = ch.map(FileChannel.MapMode.READ_ONLY, 0, size, arena);
          long n = (size + page - 1) / page;
          MemorySegment vec = arena.allocate(n);
          int rc = (int) mincore.invokeExact(seg, size, vec);
          if (rc != 0) throw new IOException("mincore failed on " + p);
          long start = -1;
          for (long i = 0; i <= n; i++) {
            boolean res = i < n && (vec.get(ValueLayout.JAVA_BYTE, i) & 1) != 0;
            if (res && start < 0) start = i;
            if (!res && start >= 0) {
              if (sb.length() > 0) sb.append(',');
              sb.append(start).append('-').append(i - 1);
              start = -1;
            }
          }
        } catch (IOException e) {
          // a segment file deleted by a merge between listing and mapping
          sb.append("ERR");
        }
      }
      out.print(p); out.print('\t'); out.print(size); out.print('\t'); out.println(sb);
    }
    out.flush();
  }
}
