package com.droidforge.spotifycarbridge;

import androidx.annotation.Nullable;

/**
 * Result of a fail-closed structural resolve against Spotify's dex files.
 * Class names are binary-name form suitable for {@link Class#forName(String)}
 * (e.g. {@code p.y34}), never hardcoded into production hook installers.
 */
public final class ResolvedSpotifyHooks {

    /** Configurator match: {@code boolean (String)} that selects the AA browse tree. */
    public final String configuratorClass;
    public final String configuratorMethod;

    /** Trust gate: {@code boolean (int, String)} that decides MBS caller trust. */
    public final String trustClass;
    public final String trustMethod;

    /** Optional diagnostics: onGetRoot-like method name in the trust class, or null. */
    @Nullable
    public final String onGetRootMethod;

    public ResolvedSpotifyHooks(
            String configuratorClass,
            String configuratorMethod,
            String trustClass,
            String trustMethod,
            @Nullable String onGetRootMethod) {
        this.configuratorClass = configuratorClass;
        this.configuratorMethod = configuratorMethod;
        this.trustClass = trustClass;
        this.trustMethod = trustMethod;
        this.onGetRootMethod = onGetRootMethod;
    }

    @Override
    public String toString() {
        return "ResolvedSpotifyHooks{cfg=" + configuratorClass + "." + configuratorMethod
                + "(String)Z, trust=" + trustClass + "." + trustMethod
                + "(int,String)Z, onGetRoot=" + onGetRootMethod + "}";
    }
}
