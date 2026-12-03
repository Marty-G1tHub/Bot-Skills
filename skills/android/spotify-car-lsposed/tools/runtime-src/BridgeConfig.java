package com.droidforge.spotifycarbridge;

/**
 * Static configuration for the SpotifyCarBridge LSPosed module.
 *
 * <p>Car+ hooks use stable (non-obfuscated) class names verified on 17.32.1.
 * Spotify hooks are located at runtime by {@link SpotifyStructureResolver}
 * using MediaBrowser marker strings / method shapes — obfuscated {@code p.*}
 * names are never hardcoded in the installer.
 */
public final class BridgeConfig {

    public static final String TAG = "SpotifyCarBridge";

    public static final String CARPLUS_PACKAGE = "com.oplus.ocar";
    public static final String SPOTIFY_PACKAGE = "com.spotify.music";

    /** Car+ analysed build (diagnostics). */
    public static final String EXPECTED_CARPLUS_VERSION = "17.32.1";

    /**
     * Golden Spotify build used for unit tests of the structural resolver.
     * Runtime does not require this version; it resolves by structure.
     */
    public static final String GOLDEN_SPOTIFY_VERSION = "9.1.94.1929";

    // ---- Car+ side (stable names) ----
    public static final String OCAR_CERTIFIED_COLLECTOR =
            "com.oplus.ocar.appmanager.impl.OCarApps$1$1";
    public static final String OCAR_COLLECTOR_METHOD = "a";
    public static final String CERTIFIED_APP_INFO =
            "com.oplus.ocar.carcontrol.CertifiedAppInfo";
    public static final String KOTLIN_CONTINUATION = "kotlin.coroutines.Continuation";

    /**
     * launchParams mirrors Netease Cloud Music (media, no hard-coded className) so
     * Car+ resolves Spotify's real MediaBrowserService via PackageManager.
     */
    public static final String SPOTIFY_LAUNCH_PARAMS =
            "{\"appType\":\"media\",\"continuable\":false}";

    private BridgeConfig() {
    }
}
