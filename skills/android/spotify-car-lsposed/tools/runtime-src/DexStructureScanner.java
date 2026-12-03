package com.droidforge.spotifycarbridge;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Minimal Dalvik dex reader used only to locate MediaBrowser hook targets by
 * stable string / type / prototype features (not by obfuscated class names).
 *
 * Fail-closed callers must require exactly one match per selector.
 */
final class DexStructureScanner {

    static final String AA_ROOT = "spotify_media_browser_root_android_auto";
    static final String GEARHEAD = "com.google.android.projection.gearhead";
    static final String IGNORING =
            "MBS: onGetRoot: IGNORING request from untrusted package %s";
    static final String MBS_SERVICE =
            "Lcom/spotify/mediabrowserservice/mediabrowserservice/SpotifyMediaBrowserService;";
    static final String ON_GET_ROOT_LOG = "MBS: onGetRoot string=%s";

    static final class MethodRef {
        final String classBinaryName; // p.y34
        final String methodName;
        final String shorty;
        final int codeOff;

        MethodRef(String classBinaryName, String methodName, String shorty, int codeOff) {
            this.classBinaryName = classBinaryName;
            this.methodName = methodName;
            this.shorty = shorty;
            this.codeOff = codeOff;
        }

        @Override
        public String toString() {
            return classBinaryName + "." + methodName + "/" + shorty;
        }
    }

    static final class ScanResult {
        final List<MethodRef> configuratorMatches = new ArrayList<>();
        final List<MethodRef> trustMatches = new ArrayList<>();
        final List<MethodRef> onGetRootMatches = new ArrayList<>();
    }

    private DexStructureScanner() {
    }

    static ScanResult scan(byte[] dex) {
        ScanResult out = new ScanResult();
        if (dex == null || dex.length < 100) {
            return out;
        }
        if (dex[0] != 'd' || dex[1] != 'e' || dex[2] != 'x' || dex[3] != '\n') {
            return out;
        }
        ByteBuffer buf = ByteBuffer.wrap(dex).order(ByteOrder.LITTLE_ENDIAN);

        int stringIdsSize = buf.getInt(56);
        int stringIdsOff = buf.getInt(60);
        int typeIdsSize = buf.getInt(64);
        int typeIdsOff = buf.getInt(68);
        int protoIdsSize = buf.getInt(72);
        int protoIdsOff = buf.getInt(76);
        int methodIdsSize = buf.getInt(88);
        int methodIdsOff = buf.getInt(92);
        int classDefsSize = buf.getInt(96);
        int classDefsOff = buf.getInt(100);

        String[] strings = new String[stringIdsSize];
        for (int i = 0; i < stringIdsSize; i++) {
            int off = buf.getInt(stringIdsOff + 4 * i);
            strings[i] = readString(dex, off);
        }

        String[] types = new String[typeIdsSize];
        for (int i = 0; i < typeIdsSize; i++) {
            types[i] = strings[buf.getInt(typeIdsOff + 4 * i)];
        }

        class Proto {
            final String shorty;
            final String ret;
            final String[] params;
            Proto(String shorty, String ret, String[] params) {
                this.shorty = shorty;
                this.ret = ret;
                this.params = params;
            }
        }
        Proto[] protos = new Proto[protoIdsSize];
        for (int i = 0; i < protoIdsSize; i++) {
            int o = protoIdsOff + 12 * i;
            String shorty = strings[buf.getInt(o)];
            String ret = types[buf.getInt(o + 4)];
            int paramsOff = buf.getInt(o + 8);
            String[] params;
            if (paramsOff == 0) {
                params = new String[0];
            } else {
                int sz = buf.getInt(paramsOff);
                params = new String[sz];
                for (int j = 0; j < sz; j++) {
                    params[j] = types[buf.getShort(paramsOff + 4 + 2 * j) & 0xffff];
                }
            }
            protos[i] = new Proto(shorty, ret, params);
        }

        class MethodId {
            final int classIdx;
            final int protoIdx;
            final String name;
            MethodId(int classIdx, int protoIdx, String name) {
                this.classIdx = classIdx;
                this.protoIdx = protoIdx;
                this.name = name;
            }
        }
        MethodId[] methods = new MethodId[methodIdsSize];
        for (int i = 0; i < methodIdsSize; i++) {
            int o = methodIdsOff + 8 * i;
            int cls = buf.getShort(o) & 0xffff;
            int proto = buf.getShort(o + 2) & 0xffff;
            String name = strings[buf.getInt(o + 4)];
            methods[i] = new MethodId(cls, proto, name);
        }

        Integer gearIdx = indexOf(strings, GEARHEAD);
        Integer aaIdx = indexOf(strings, AA_ROOT);
        Integer ignIdx = indexOf(strings, IGNORING);
        Integer onGetLogIdx = indexOf(strings, ON_GET_ROOT_LOG);
        Integer svcTypeIdx = indexOf(types, MBS_SERVICE);

        Set<String> classesWithAa = new HashSet<>();
        Set<String> classesWithIgn = new HashSet<>();
        Map<String, List<MethodRef>> configByClass = new HashMap<>();
        Map<String, List<MethodRef>> trustByClass = new HashMap<>();
        Map<String, List<MethodRef>> onGetByClass = new HashMap<>();

        for (int ci = 0; ci < classDefsSize; ci++) {
            int o = classDefsOff + 32 * ci;
            int classIdx = buf.getInt(o);
            int classDataOff = buf.getInt(o + 24);
            if (classDataOff == 0) {
                continue;
            }
            String typeDesc = types[classIdx];
            String binary = descriptorToBinaryName(typeDesc);
            if (binary == null) {
                continue;
            }

            int[] p = new int[]{classDataOff};
            int staticFieldsSize = readUleb(dex, p);
            int instanceFieldsSize = readUleb(dex, p);
            int directMethodsSize = readUleb(dex, p);
            int virtualMethodsSize = readUleb(dex, p);
            for (int i = 0; i < staticFieldsSize + instanceFieldsSize; i++) {
                readUleb(dex, p);
                readUleb(dex, p);
            }

            int methodIndex = 0;
            for (int i = 0; i < directMethodsSize + virtualMethodsSize; i++) {
                if (i == directMethodsSize) {
                    methodIndex = 0;
                }
                methodIndex += readUleb(dex, p);
                readUleb(dex, p); // access
                int codeOff = readUleb(dex, p);
                MethodId mid = methods[methodIndex];
                Proto proto = protos[mid.protoIdx];
                Set<Integer> strRefs = new HashSet<>();
                Set<Integer> typeRefs = new HashSet<>();
                collectCodeRefs(dex, codeOff, strRefs, typeRefs);

                if (aaIdx != null && strRefs.contains(aaIdx)) {
                    classesWithAa.add(binary);
                }
                if (ignIdx != null && strRefs.contains(ignIdx)) {
                    classesWithIgn.add(binary);
                }

                boolean retBool = "Z".equals(proto.ret);
                if (retBool
                        && proto.params.length == 1
                        && "Ljava/lang/String;".equals(proto.params[0])
                        && gearIdx != null
                        && strRefs.contains(gearIdx)) {
                    configByClass
                            .computeIfAbsent(binary, k -> new ArrayList<>())
                            .add(new MethodRef(binary, mid.name, proto.shorty, codeOff));
                }

                if (retBool
                        && proto.params.length == 2
                        && "I".equals(proto.params[0])
                        && "Ljava/lang/String;".equals(proto.params[1])
                        && svcTypeIdx != null
                        && typeRefs.contains(svcTypeIdx)) {
                    trustByClass
                            .computeIfAbsent(binary, k -> new ArrayList<>())
                            .add(new MethodRef(binary, mid.name, proto.shorty, codeOff));
                }

                // onGetRoot-ish: (String, int, *)* that logs ON_GET_ROOT_LOG
                if (onGetLogIdx != null
                        && strRefs.contains(onGetLogIdx)
                        && proto.params.length == 3
                        && "Ljava/lang/String;".equals(proto.params[0])
                        && "I".equals(proto.params[1])) {
                    onGetByClass
                            .computeIfAbsent(binary, k -> new ArrayList<>())
                            .add(new MethodRef(binary, mid.name, proto.shorty, codeOff));
                }
            }
        }

        for (String cls : classesWithAa) {
            List<MethodRef> list = configByClass.get(cls);
            if (list != null) {
                out.configuratorMatches.addAll(list);
            }
        }
        for (String cls : classesWithIgn) {
            List<MethodRef> list = trustByClass.get(cls);
            if (list != null) {
                out.trustMatches.addAll(list);
            }
            List<MethodRef> og = onGetByClass.get(cls);
            if (og != null) {
                out.onGetRootMatches.addAll(og);
            }
        }
        return out;
    }

    private static Integer indexOf(String[] arr, String target) {
        for (int i = 0; i < arr.length; i++) {
            if (target.equals(arr[i])) {
                return i;
            }
        }
        return null;
    }

    private static String descriptorToBinaryName(String desc) {
        if (desc == null || desc.length() < 3 || desc.charAt(0) != 'L' || desc.charAt(desc.length() - 1) != ';') {
            return null;
        }
        return desc.substring(1, desc.length() - 1).replace('/', '.');
    }

    private static String readString(byte[] dex, int off) {
        int[] p = new int[]{off};
        readUleb(dex, p); // utf16 length
        int start = p[0];
        int end = start;
        while (end < dex.length && dex[end] != 0) {
            end++;
        }
        return new String(dex, start, end - start, StandardCharsets.UTF_8);
    }

    private static int readUleb(byte[] dex, int[] p) {
        int result = 0;
        int shift = 0;
        while (true) {
            int b = dex[p[0]++] & 0xff;
            result |= (b & 0x7f) << shift;
            if ((b & 0x80) == 0) {
                return result;
            }
            shift += 7;
        }
    }

    /** Walk insns; collect const-string / const-string/jumbo / const-class indices. */
    private static void collectCodeRefs(
            byte[] dex, int codeOff, Set<Integer> strRefs, Set<Integer> typeRefs) {
        if (codeOff <= 0) {
            return;
        }
        ByteBuffer buf = ByteBuffer.wrap(dex).order(ByteOrder.LITTLE_ENDIAN);
        int insnsSize = buf.getInt(codeOff + 12);
        int start = codeOff + 16;
        int end = start + insnsSize * 2;
        int pos = start;
        while (pos + 2 <= end) {
            int op = dex[pos] & 0xff;
            if (op == 0x1a && pos + 4 <= end) { // const-string
                strRefs.add(buf.getShort(pos + 2) & 0xffff);
                pos += 4;
                continue;
            }
            if (op == 0x1b && pos + 6 <= end) { // const-string/jumbo
                strRefs.add(buf.getInt(pos + 2));
                pos += 6;
                continue;
            }
            if (op == 0x1c && pos + 4 <= end) { // const-class
                typeRefs.add(buf.getShort(pos + 2) & 0xffff);
                pos += 4;
                continue;
            }
            if (op == 0x26 || op == 0x2b || op == 0x2c) {
                // fill-array-data / packed-switch / sparse-switch — 3 code units
                pos += 6;
                continue;
            }
            int w = insnWidthUnits(op);
            pos += w * 2;
        }
    }

    /** Dalvik code-unit widths for non-payload opcodes (sufficient for ref scan). */
    private static int insnWidthUnits(int op) {
        switch (op) {
            case 0x01: case 0x04: case 0x07: case 0x0a: case 0x0b: case 0x0c: case 0x0d:
            case 0x0e: case 0x0f: case 0x10: case 0x11: case 0x12: case 0x1d: case 0x1e:
            case 0x21: case 0x27: case 0x28:
                return 1;
            case 0x02: case 0x05: case 0x08: case 0x13: case 0x15: case 0x19: case 0x1a:
            case 0x1c: case 0x1f: case 0x20: case 0x22: case 0x23: case 0x29: case 0x2d:
            case 0x2e: case 0x2f: case 0x30: case 0x31: case 0x32: case 0x33: case 0x34:
            case 0x35: case 0x36: case 0x37: case 0x38: case 0x39: case 0x3a: case 0x3b:
            case 0x3c: case 0x3d:
                return 2;
            case 0x03: case 0x06: case 0x09: case 0x14: case 0x16: case 0x17: case 0x1b:
            case 0x24: case 0x25: case 0x2a: case 0x6e: case 0x6f: case 0x70: case 0x71:
            case 0x72: case 0x74: case 0x75: case 0x76: case 0x77: case 0x78:
                return 3;
            case 0x18:
                return 5; // const-wide
            default:
                if (op >= 0x44 && op <= 0x6d) return 2;
                if (op >= 0x7b && op <= 0x8f) return 1;
                if (op >= 0x90 && op <= 0xaf) return 2;
                if (op >= 0xb0 && op <= 0xcf) return 1;
                if (op >= 0xd0 && op <= 0xe2) return 2;
                return 1;
        }
    }
}
