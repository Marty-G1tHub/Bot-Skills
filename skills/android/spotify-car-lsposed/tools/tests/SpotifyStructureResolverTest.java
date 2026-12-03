package com.droidforge.spotifycarbridge;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.assertFalse;
import static org.junit.Assume.assumeTrue;

import org.junit.Test;

import java.io.File;
import java.util.Collections;

/**
 * Golden + fail-closed tests for the structural Spotify MediaBrowser resolver.
 *
 * <p>Obfuscated names appear ONLY as asserts against the known golden APK
 * {@code 9.1.94.1929}. Production code never hardcodes them.
 */
public class SpotifyStructureResolverTest {

    private static File goldenApk() {
        // Only explicit test inputs and project-relative fixtures; never another machine path.
        String[] candidates = {
                System.getenv("SPOTIFY_GOLDEN_APK"),
                System.getProperty("spotify.goldenApk"),
                "src/test/resources/spotify-9.1.94.1929.apk"
        };
        for (String c : candidates) {
            if (c == null) continue;
            File f = new File(c);
            if (f.isFile() && f.length() > 1_000_000) {
                return f;
            }
        }
        return null;
    }

    @Test
    public void golden941929_resolvesUniqueConfiguratorAndTrust() {
        File apk = goldenApk();
        assumeTrue("golden Spotify APK not present", apk != null);

        ResolveStatus status = SpotifyStructureResolver.resolveApk(apk);
        assertTrue("resolve failed: " + status.kind + " " + status.detail, status.isOk());
        ResolvedSpotifyHooks h = status.hooks;
        assertNotNull(h);

        // Golden asserts — pinned to analysed 9.1.94.1929 only.
        assertEquals("p.y34", h.configuratorClass);
        assertEquals("b", h.configuratorMethod);
        assertEquals("p.j4a1", h.trustClass);
        assertEquals("d", h.trustMethod);
        // onGetRoot diag is best-effort unique
        assertEquals("b", h.onGetRootMethod);
    }

    @Test
    public void emptyDexList_isNoMatch() {
        ResolveStatus status = SpotifyStructureResolver.resolveDexes(Collections.emptyList());
        assertEquals(ResolveStatus.Kind.NO_MATCH, status.kind);
        assertNull(status.hooks);
    }

    @Test
    public void garbageBytes_isNoMatch() {
        ResolveStatus status = SpotifyStructureResolver.resolveDexes(
                Collections.singletonList("not a dex".getBytes()));
        assertEquals(ResolveStatus.Kind.NO_MATCH, status.kind);
    }

    @Test
    public void missingApk_isBadInput() {
        ResolveStatus status = SpotifyStructureResolver.resolveApk(new File("/no/such/file.apk"));
        assertEquals(ResolveStatus.Kind.BAD_INPUT, status.kind);
    }

    @Test
    public void markers_areExact() {
        assertEquals("spotify_media_browser_root_android_auto", DexStructureScanner.AA_ROOT);
        assertTrue(DexStructureScanner.IGNORING.endsWith("%s"));
        assertFalse(DexStructureScanner.IGNORING.contains("ocar"));
    }
}
