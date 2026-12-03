package com.droidforge.spotifycarbridge;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Enumeration;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/**
 * Cross-version Spotify MediaBrowser hook locator (fail-closed).
 *
 * <p>Scans only {@code classes*.dex} entries. Each entry is size-bounded and
 * checked for a {@code dex\n} header before full parse. Marker-byte prefilter
 * skips unrelated dex files.
 */
public final class SpotifyStructureResolver {

    /** Soft cap per dex entry (Spotify multidex pieces are typically &lt; 16 MiB). */
    static final int MAX_DEX_BYTES = 32 * 1024 * 1024;

    private SpotifyStructureResolver() {
    }

    public static ResolveStatus resolveApk(File apk) {
        if (apk == null || !apk.isFile()) {
            return ResolveStatus.fail(ResolveStatus.Kind.BAD_INPUT, "apk missing");
        }
        try (ZipFile zip = new ZipFile(apk)) {
            List<byte[]> dexes = new ArrayList<>();
            Enumeration<? extends ZipEntry> en = zip.entries();
            while (en.hasMoreElements()) {
                ZipEntry e = en.nextElement();
                if (e.isDirectory()) {
                    continue;
                }
                String name = e.getName();
                // Ignore nested paths / assets — only root-level classes*.dex
                if (name.contains("/") || !name.startsWith("classes") || !name.endsWith(".dex")) {
                    continue;
                }
                long declared = e.getSize();
                if (declared > MAX_DEX_BYTES) {
                    return ResolveStatus.fail(ResolveStatus.Kind.BAD_INPUT,
                            name + " declared size " + declared + " > cap");
                }
                byte[] data = readBounded(zip.getInputStream(e), MAX_DEX_BYTES);
                if (data.length < 8
                        || data[0] != 'd' || data[1] != 'e' || data[2] != 'x' || data[3] != '\n') {
                    continue; // not a dex — skip
                }
                if (!containsAscii(data, DexStructureScanner.AA_ROOT)
                        && !containsAscii(data, "MBS: onGetRoot")
                        && !containsAscii(data, DexStructureScanner.GEARHEAD)) {
                    continue;
                }
                dexes.add(data);
            }
            return resolveDexes(dexes);
        } catch (Throwable t) {
            return ResolveStatus.fail(ResolveStatus.Kind.IO_ERROR, String.valueOf(t));
        }
    }

    public static ResolveStatus resolveDexes(List<byte[]> dexes) {
        if (dexes == null || dexes.isEmpty()) {
            return ResolveStatus.fail(ResolveStatus.Kind.NO_MATCH, "no candidate dex");
        }
        DexStructureScanner.ScanResult merged = new DexStructureScanner.ScanResult();
        for (byte[] dex : dexes) {
            DexStructureScanner.ScanResult r = DexStructureScanner.scan(dex);
            merged.configuratorMatches.addAll(r.configuratorMatches);
            merged.trustMatches.addAll(r.trustMatches);
            merged.onGetRootMatches.addAll(r.onGetRootMatches);
        }

        if (merged.configuratorMatches.isEmpty() || merged.trustMatches.isEmpty()) {
            return ResolveStatus.fail(ResolveStatus.Kind.NO_MATCH,
                    "cfg=" + merged.configuratorMatches.size()
                            + " trust=" + merged.trustMatches.size());
        }
        if (merged.configuratorMatches.size() != 1 || merged.trustMatches.size() != 1) {
            return ResolveStatus.fail(ResolveStatus.Kind.AMBIGUOUS,
                    "cfg=" + merged.configuratorMatches
                            + " trust=" + merged.trustMatches);
        }

        DexStructureScanner.MethodRef cfg = merged.configuratorMatches.get(0);
        DexStructureScanner.MethodRef trust = merged.trustMatches.get(0);
        String onGet = null;
        if (merged.onGetRootMatches.size() == 1
                && trust.classBinaryName.equals(merged.onGetRootMatches.get(0).classBinaryName)) {
            onGet = merged.onGetRootMatches.get(0).methodName;
        }
        return ResolveStatus.ok(new ResolvedSpotifyHooks(
                cfg.classBinaryName,
                cfg.methodName,
                trust.classBinaryName,
                trust.methodName,
                onGet));
    }

    private static boolean containsAscii(byte[] data, String ascii) {
        byte[] needle = ascii.getBytes(java.nio.charset.StandardCharsets.US_ASCII);
        int n = needle.length;
        if (n == 0 || data.length < n) {
            return false;
        }
        outer:
        for (int i = 0; i <= data.length - n; i++) {
            for (int j = 0; j < n; j++) {
                if (data[i + j] != needle[j]) {
                    continue outer;
                }
            }
            return true;
        }
        return false;
    }

    private static byte[] readBounded(InputStream in, int max) throws java.io.IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream(Math.min(max, 1 << 20));
        byte[] buf = new byte[8192];
        int total = 0;
        int n;
        while ((n = in.read(buf)) >= 0) {
            total += n;
            if (total > max) {
                throw new java.io.IOException("dex entry exceeds " + max + " bytes");
            }
            bos.write(buf, 0, n);
        }
        return bos.toByteArray();
    }
}
