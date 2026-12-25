import com.android.tools.smali.baksmali.Adaptors.ClassDefinition;
import com.android.tools.smali.baksmali.BaksmaliOptions;
import com.android.tools.smali.baksmali.formatter.BaksmaliWriter;
import com.android.tools.smali.dexlib2.DexFileFactory;
import com.android.tools.smali.dexlib2.Opcodes;
import com.android.tools.smali.dexlib2.dexbacked.DexBackedDexFile;
import com.android.tools.smali.dexlib2.iface.ClassDef;
import com.android.tools.smali.dexlib2.iface.MultiDexContainer;
import com.android.tools.smali.dexlib2.writer.builder.DexBuilder;
import com.android.tools.smali.dexlib2.writer.io.FileDataStore;
import com.android.tools.smali.smali.smaliFlexLexer;
import com.android.tools.smali.smali.smaliParser;
import com.android.tools.smali.smali.smaliTreeWalker;
import org.antlr.runtime.CommonTokenStream;
import org.antlr.runtime.tree.CommonTree;
import org.antlr.runtime.tree.CommonTreeNodeStream;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;

public class DexTool {
    static String classToRelPath(String desc) {
        if (desc.startsWith("L") && desc.endsWith(";")) {
            return desc.substring(1, desc.length() - 1) + ".smali";
        }
        return desc + ".smali";
    }

    static BaksmaliOptions makeOpts() {
        BaksmaliOptions opts = new BaksmaliOptions();
        opts.localsDirective = true;
        opts.debugInfo = false;
        return opts;
    }

    static String disassembleClass(ClassDef cd, BaksmaliOptions opts) throws IOException {
        StringWriter sw = new StringWriter(4096);
        BaksmaliWriter bw = new BaksmaliWriter(sw);
        new ClassDefinition(opts, cd).writeTo(bw);
        bw.flush();
        return sw.toString();
    }

    static void assembleSmali(String smaliText, String sourceName, DexBuilder builder, int api) throws Exception {
        byte[] bytes = smaliText.getBytes(StandardCharsets.UTF_8);
        try (InputStreamReader isr = new InputStreamReader(new ByteArrayInputStream(bytes), StandardCharsets.UTF_8)) {
            smaliFlexLexer lexer = new smaliFlexLexer(isr, api);
            lexer.sourceFile = new File(sourceName);
            CommonTokenStream tokens = new CommonTokenStream(lexer);
            smaliParser parser = new smaliParser(tokens);
            var result = parser.smali_file();
            if (parser.state.syntaxErrors > 0 || lexer.lexerErrors > 0) {
                throw new RuntimeException("Smali syntax/lexer error in " + sourceName
                        + " (syntax=" + parser.state.syntaxErrors + ", lexer=" + lexer.lexerErrors + ")");
            }
            CommonTree tree = result.tree;
            CommonTreeNodeStream treeStream = new CommonTreeNodeStream(tree);
            treeStream.tokens = tokens;
            smaliTreeWalker walker = new smaliTreeWalker(treeStream);
            walker.opcodes = new Opcodes(api, -1);
            walker.dexBuilder = builder;
            walker.smali_file();
            if (walker.state.syntaxErrors > 0) {
                throw new RuntimeException("Smali walker error in " + sourceName + " (errors=" + walker.state.syntaxErrors + ")");
            }
        }
    }

    @SuppressWarnings("unchecked")
    static void cmdDump(String apkPath, String outDir, List<String> filters) throws Exception {
        Opcodes op = new Opcodes(37, -1);
        MultiDexContainer container = DexFileFactory.loadDexContainer(new File(apkPath), op);
        BaksmaliOptions opts = makeOpts();
        Path outRoot = Paths.get(outDir);
        Files.createDirectories(outRoot);
        List<String> names = (List<String>) container.getDexEntryNames();
        System.out.println("Container " + apkPath + " has " + names.size() + " dex entries: " + names);
        int dumped = 0;
        for (String name : names) {
            DexBackedDexFile df = container.getEntry(name).getDexFile();
            for (Object obj : (Collection<?>) df.classSection) {
                ClassDef cd = (ClassDef) obj;
                String desc = cd.getType();
                boolean hit = false;
                for (String f : filters) {
                    if (desc.equals(f) || desc.contains(f)) {
                        hit = true;
                        break;
                    }
                }
                if (hit) {
                    String smali = disassembleClass(cd, opts);
                    Path p = outRoot.resolve(classToRelPath(desc));
                    Files.createDirectories(p.getParent());
                    Files.writeString(p, smali, StandardCharsets.UTF_8);
                    System.out.println("  DUMP [" + name + "] " + desc + " -> " + p);
                    dumped++;
                }
            }
        }
        System.out.println("Total dumped: " + dumped);
    }

    @SuppressWarnings("unchecked")
    static void cmdGrep(String apkPath, String needle, String outDir) throws Exception {
        Opcodes op = new Opcodes(37, -1);
        MultiDexContainer container = DexFileFactory.loadDexContainer(new File(apkPath), op);
        BaksmaliOptions opts = makeOpts();
        Path outRoot = outDir != null ? Paths.get(outDir) : null;
        if (outRoot != null) Files.createDirectories(outRoot);
        int hits = 0;
        for (String name : (List<String>) container.getDexEntryNames()) {
            DexBackedDexFile df = container.getEntry(name).getDexFile();
            for (Object obj : (Collection<?>) df.classSection) {
                ClassDef cd = (ClassDef) obj;
                String smali = disassembleClass(cd, opts);
                if (smali.contains(needle)) {
                    System.out.println("  HIT [" + name + "] " + cd.getType());
                    if (outRoot != null) {
                        Path p = outRoot.resolve(classToRelPath(cd.getType()));
                        Files.createDirectories(p.getParent());
                        Files.writeString(p, smali, StandardCharsets.UTF_8);
                    }
                    hits++;
                }
            }
        }
        System.out.println("Total grep hits for '" + needle + "': " + hits);
    }

    @SuppressWarnings("unchecked")
    static void cmdRebuild(String apkPath, String outDexDir, String overrideDir) throws Exception {
        long t0 = System.currentTimeMillis();
        Opcodes op = new Opcodes(37, -1);
        MultiDexContainer container = DexFileFactory.loadDexContainer(new File(apkPath), op);
        List<String> names = (List<String>) container.getDexEntryNames();
        Path outRoot = Paths.get(outDexDir);
        Files.createDirectories(outRoot);

        Map<String, String> overrides = new HashMap<>();
        Path ovRoot = Paths.get(overrideDir);
        if (Files.isDirectory(ovRoot)) {
            Files.walk(ovRoot).filter(p -> p.toString().endsWith(".smali")).forEach(p -> {
                try {
                    String content = Files.readString(p, StandardCharsets.UTF_8);
                    for (String line : content.split("\n")) {
                        String t = line.trim();
                        if (t.startsWith(".class ")) {
                            String[] pts = t.split("\\s+");
                            String desc = pts[pts.length - 1];
                            overrides.put(desc, content);
                            System.out.println("  OVERRIDE loaded: " + desc + " (" + p.getFileName() + ")");
                            break;
                        }
                    }
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
            });
        }

        Set<String> applied = ConcurrentHashMap.newKeySet();
        ExecutorService pool = Executors.newFixedThreadPool(Math.min(Math.max(1, names.size()), 6));
        List<Future<?>> futures = new ArrayList<>();

        for (int i = 0; i < names.size(); i++) {
            final int idx = i;
            final String entryName = names.get(i);
            final String outFileName = (idx == 0) ? "classes.dex" : ("classes" + (idx + 1) + ".dex");
            futures.add(pool.submit(() -> {
                try {
                    long ts = System.currentTimeMillis();
                    DexBackedDexFile df = container.getEntry(entryName).getDexFile();
                    boolean isMultiContainer = names.size() > 1 && names.get(1).contains("/");
                    boolean hasOverride = false;
                    for (Object obj : (Collection<?>) df.classSection) {
                        if (overrides.containsKey(((ClassDef) obj).getType())) {
                            hasOverride = true;
                            break;
                        }
                    }
                    if (!hasOverride && !isMultiContainer) {
                        System.out.println("  SKIP " + outFileName + " (0 overrides, keeping original)");
                        return;
                    }
                    int api = 34; // API 34 writes DEX v040 with 112-byte header (API 35 writes v041 magic with 112B header which ART rejects!)
                    BaksmaliOptions opts = makeOpts();
                    DexBuilder builder = new DexBuilder(new Opcodes(api, -1));
                    int count = 0;
                    int patchedCount = 0;
                    for (Object obj : (Collection<?>) df.classSection) {
                        ClassDef cd = (ClassDef) obj;
                        String desc = cd.getType();
                        String smali;
                        if (overrides.containsKey(desc)) {
                            smali = overrides.get(desc);
                            applied.add(desc);
                            patchedCount++;
                            if (smali.contains("# DROP_CLASS")) {
                                continue;
                            }
                        } else {
                            smali = disassembleClass(cd, opts);
                        }
                        assembleSmali(smali, desc, builder, api);
                        count++;
                    }
                    File outFile = outRoot.resolve(outFileName).toFile();
                    if (outFile.exists()) outFile.delete();
                    builder.writeTo(new FileDataStore(outFile));
                    System.out.println("  BUILT " + outFileName + " (from " + entryName + ", api=" + api
                            + ", classes=" + count + ", patched=" + patchedCount + ", "
                            + (outFile.length() / 1024) + " KB in " + (System.currentTimeMillis() - ts) + "ms)");
                } catch (Exception e) {
                    throw new RuntimeException("Failed rebuilding " + entryName, e);
                }
            }));
        }
        pool.shutdown();
        for (Future<?> f : futures) {
            f.get();
        }
        for (String k : overrides.keySet()) {
            if (!applied.contains(k)) {
                throw new RuntimeException("Override class NOT found in APK/JAR: " + k);
            }
        }
        System.out.println("REBUILD COMPLETE in " + (System.currentTimeMillis() - t0) + "ms (" + names.size() + " dex files)");
    }

    static void cmdAssemble(String smaliDir, String outDexPath) throws Exception {
        int api = 34;
        DexBuilder builder = new DexBuilder(new Opcodes(api, -1));
        int[] count = {0};
        Files.walk(Paths.get(smaliDir)).filter(p -> p.toString().endsWith(".smali")).forEach(p -> {
            try {
                assembleSmali(Files.readString(p, StandardCharsets.UTF_8), p.toString(), builder, api);
                count[0]++;
            } catch (Exception e) {
                throw new RuntimeException("Failed assembling " + p, e);
            }
        });
        File outFile = new File(outDexPath);
        if (outFile.getParentFile() != null) outFile.getParentFile().mkdirs();
        if (outFile.exists()) outFile.delete();
        builder.writeTo(new FileDataStore(outFile));
        System.out.println("  ASSEMBLED " + outDexPath + " (api=" + api + ", classes=" + count[0] + ", " + (outFile.length() / 1024) + " KB)");
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 3) {
            System.err.println("Usage: DexTool dump <apk> <outDir> <filter...> | grep <apk> <needle> [outDir] | rebuild <apk> <outDexDir> <overrideDir> | assemble <smaliDir> <outDex>");
            System.exit(1);
        }
        switch (args[0]) {
            case "dump":
                cmdDump(args[1], args[2], Arrays.asList(args).subList(3, args.length));
                break;
            case "grep":
                cmdGrep(args[1], args[2], args.length > 3 ? args[3] : null);
                break;
            case "rebuild":
                cmdRebuild(args[1], args[2], args[3]);
                break;
            case "assemble":
                cmdAssemble(args[1], args[2]);
                break;
            default:
                throw new IllegalArgumentException("Unknown command: " + args[0]);
        }
    }
}
