package com.droidforge.spotifycarbridge;

import java.util.ArrayList;
import java.util.List;

/**
 * Pure, Android-free decision + copy logic for injecting Spotify into Car+'s
 * certified app list. Isolated from Xposed so it is unit-testable.
 *
 * Invariants:
 *   - Never mutates the original list (returns an immutable-style copy, or the
 *     SAME reference unchanged when no injection is warranted).
 *   - Idempotent: if Spotify is already present, returns the original unchanged.
 *   - Fail-safe: only acts on a NON-EMPTY list whose elements are genuine
 *     CertifiedAppInfo instances (verified by the caller's type check), so it
 *     cannot accidentally mutate an unexpected list type or
 *     seed an empty failed-cache list.
 */
public final class CertifiedListInjector {

    /** Reads the app package name from a CertifiedAppInfo-like element. */
    public interface PackageReader {
        String packageOf(Object element) throws Exception;
    }

    private CertifiedListInjector() {
    }

    /**
     * @return true when {@code list} is a non-empty list whose first non-null
     *         element is exactly an instance of {@code certifiedAppInfoClass}.
     */
    public static boolean looksLikeCertifiedList(Object list, Class<?> certifiedAppInfoClass) {
        if (!(list instanceof List)) {
            return false;
        }
        List<?> l = (List<?>) list;
        if (l.isEmpty()) {
            return false; // never touch empty / failed-cache lists
        }
        for (Object e : l) {
            if (e == null) {
                continue;
            }
            return certifiedAppInfoClass != null
                    && certifiedAppInfoClass.isInstance(e);
        }
        return false;
    }

    public static boolean containsPackage(List<?> list, String pkg, PackageReader reader) {
        if (list == null) {
            return false;
        }
        for (Object e : list) {
            if (e == null) {
                continue;
            }
            try {
                if (pkg.equals(reader.packageOf(e))) {
                    return true;
                }
            } catch (Exception ignored) {
                // Not a CertifiedAppInfo element; skip.
            }
        }
        return false;
    }

    /**
     * Returns a NEW list = original + spotifyEntry. Caller guarantees spotifyEntry
     * is non-null and the package is absent. The original list is never modified.
     */
    public static List<Object> appendedCopy(List<?> original, Object spotifyEntry) {
        ArrayList<Object> copy = new ArrayList<>(original.size() + 1);
        copy.addAll(original);
        copy.add(spotifyEntry);
        return copy;
    }
}
