package com.droidforge.spotifycarbridge;

import androidx.annotation.Nullable;

/** Fail-closed outcome of {@link SpotifyStructureResolver}. */
public final class ResolveStatus {

    public enum Kind {
        OK,
        NO_MATCH,
        AMBIGUOUS,
        IO_ERROR,
        BAD_INPUT
    }

    public final Kind kind;
    @Nullable public final ResolvedSpotifyHooks hooks;
    @Nullable public final String detail;

    private ResolveStatus(Kind kind, @Nullable ResolvedSpotifyHooks hooks, @Nullable String detail) {
        this.kind = kind;
        this.hooks = hooks;
        this.detail = detail;
    }

    public static ResolveStatus ok(ResolvedSpotifyHooks hooks) {
        return new ResolveStatus(Kind.OK, hooks, null);
    }

    public static ResolveStatus fail(Kind kind, String detail) {
        return new ResolveStatus(kind, null, detail);
    }

    public boolean isOk() {
        return kind == Kind.OK && hooks != null;
    }
}
