package com.droidforge.spotifycarbridge;

import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.os.Build;
import android.util.Log;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.annotation.RequiresApi;

import java.io.File;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

import io.github.libxposed.api.XposedInterface;
import io.github.libxposed.api.XposedModule;

/**
 * SpotifyCarBridge — libxposed API 102.
 *
 * <p>Car+: inject Spotify into certified MBS list (stable names).
 * Spotify: background structural resolve → atomic install of configurator +
 * trust (+ optional onGetRoot diag). Fail-closed; never leaves a half-installed
 * Spotify hook set. Ordinary Spotify use stays stock until/unless resolve OK.
 */
public class SpotifyCarBridgeModule extends XposedModule {

    private final AtomicBoolean spotifyResolveStarted = new AtomicBoolean(false);
    private final AtomicBoolean spotifyHooksInstalled = new AtomicBoolean(false);
    private final AtomicReference<ResolvedSpotifyHooks> resolved = new AtomicReference<>();

    @Override
    public void onModuleLoaded(@NonNull ModuleLoadedParam param) {
        log(Log.INFO, BridgeConfig.TAG,
                "module loaded in " + param.getProcessName()
                        + " (framework " + getFrameworkName() + " api " + getApiVersion() + ")");
    }

    @Override
    @RequiresApi(Build.VERSION_CODES.Q)
    public void onPackageLoaded(@NonNull PackageLoadedParam param) {
        final String pkg = param.getPackageName();
        final ClassLoader cl = param.getDefaultClassLoader();

        if (BridgeConfig.CARPLUS_PACKAGE.equals(pkg)) {
            warnOnVersion(pkg, BridgeConfig.EXPECTED_CARPLUS_VERSION, true);
            installCarPlusHook(cl);
        } else if (BridgeConfig.SPOTIFY_PACKAGE.equals(pkg)) {
            warnOnVersion(pkg, BridgeConfig.GOLDEN_SPOTIFY_VERSION, false);
            // Never block Spotify startup on dex parse — resolve off the load thread.
            startSpotifyResolveAsync(param, cl);
        }
    }

    // ---------------------------------------------------------------------
    // A) Car+
    // ---------------------------------------------------------------------
    private void installCarPlusHook(ClassLoader cl) {
        try {
            final Class<?> infoClz = cl.loadClass(BridgeConfig.CERTIFIED_APP_INFO);
            final Method getPkg = infoClz.getMethod("getAppPackageName");
            final CertifiedListInjector.PackageReader reader =
                    e -> (String) getPkg.invoke(e);

            Class<?> collector = cl.loadClass(BridgeConfig.OCAR_CERTIFIED_COLLECTOR);
            Class<?> continuation = cl.loadClass(BridgeConfig.KOTLIN_CONTINUATION);
            Method emit = collector.getDeclaredMethod(
                    BridgeConfig.OCAR_COLLECTOR_METHOD, List.class, continuation);
            emit.setAccessible(true);

            hook(emit).intercept(chain -> {
                try {
                    Object arg = chain.getArg(0);
                    if (!CertifiedListInjector.looksLikeCertifiedList(arg, infoClz)) {
                        return chain.proceed();
                    }
                    @SuppressWarnings("unchecked")
                    List<Object> list = (List<Object>) arg;
                    if (CertifiedListInjector.containsPackage(
                            list, BridgeConfig.SPOTIFY_PACKAGE, reader)) {
                        return chain.proceed();
                    }
                    Object spotify = buildSpotifyInfo(infoClz);
                    if (spotify == null) {
                        return chain.proceed();
                    }
                    List<Object> patched =
                            CertifiedListInjector.appendedCopy(list, spotify);
                    log(Log.INFO, BridgeConfig.TAG,
                            "Car+: injected Spotify (launchType=1 MBS), "
                                    + list.size() + " -> " + patched.size());
                    Object cont = chain.getArg(1);
                    return chain.proceed(new Object[]{patched, cont});
                } catch (Throwable t) {
                    log(Log.WARN, BridgeConfig.TAG, "Car+: inject skipped, original kept: " + t);
                    return chain.proceed();
                }
            });
            log(Log.INFO, BridgeConfig.TAG,
                    "Car+: hooked " + BridgeConfig.OCAR_CERTIFIED_COLLECTOR
                            + "." + BridgeConfig.OCAR_COLLECTOR_METHOD + "(List,Continuation)");
        } catch (Throwable t) {
            log(Log.ERROR, BridgeConfig.TAG,
                    "Car+: collector hook unavailable (Car+ unaffected): " + t);
        }
    }

    private Object buildSpotifyInfo(Class<?> infoClz) {
        try {
            Constructor<?> c = infoClz.getDeclaredConstructor(
                    String.class, String.class, String.class,
                    int.class, int.class,
                    String.class, String.class, String.class,
                    boolean.class, boolean.class);
            c.setAccessible(true);
            return c.newInstance(
                    "Spotify",
                    BridgeConfig.SPOTIFY_PACKAGE,
                    "1",
                    4,
                    1,
                    BridgeConfig.SPOTIFY_LAUNCH_PARAMS,
                    "media",
                    "media",
                    true,
                    true);
        } catch (Throwable t) {
            log(Log.ERROR, BridgeConfig.TAG, "Car+: build CertifiedAppInfo failed", t);
            return null;
        }
    }

    // ---------------------------------------------------------------------
    // B) Spotify — async resolve + atomic install
    // ---------------------------------------------------------------------
    private void startSpotifyResolveAsync(PackageLoadedParam param, ClassLoader cl) {
        if (!spotifyResolveStarted.compareAndSet(false, true)) {
            return;
        }
        final File apk = spotifyApkFile(param);
        if (apk == null) {
            log(Log.WARN, BridgeConfig.TAG,
                    "Spotify: APK path unavailable — hooks not installed (fail-closed)");
            return;
        }
        Thread t = new Thread(() -> {
            try {
                long t0 = System.currentTimeMillis();
                ResolveStatus status = SpotifyStructureResolver.resolveApk(apk);
                long dt = System.currentTimeMillis() - t0;
                if (!status.isOk()) {
                    log(Log.WARN, BridgeConfig.TAG,
                            "Spotify: structural resolve " + status.kind
                                    + " in " + dt + "ms — " + status.detail
                                    + " — hooks NOT installed (Spotify unchanged)");
                    return;
                }
                ResolvedSpotifyHooks hooks = status.hooks;
                resolved.set(hooks);
                log(Log.INFO, BridgeConfig.TAG,
                        "Spotify: resolved in " + dt + "ms → " + hooks);
                installResolvedHooksAtomic(cl, hooks);
            } catch (Throwable e) {
                log(Log.ERROR, BridgeConfig.TAG,
                        "Spotify: resolver thread failed — hooks NOT installed: " + e);
            }
        }, "spotify-car-bridge-resolver");
        t.setDaemon(true);
        t.start();
        log(Log.INFO, BridgeConfig.TAG,
                "Spotify: structural resolve started in background (startup not blocked)");
    }

    /**
     * Look up every required Method first. Only if lookup succeeds for
     * configurator + trust (and onGetRoot when the resolve named one) do we
     * call {@code hook()}. On any later hook failure, unhook already-installed
     * handles so we never leave a partial set.
     */
    private void installResolvedHooksAtomic(ClassLoader cl, ResolvedSpotifyHooks targets) {
        if (spotifyHooksInstalled.get()) {
            return;
        }
        Method cfgMethod;
        Method trustMethod;
        Method onGetRootMethod = null;
        try {
            Class<?> cfgClz = cl.loadClass(targets.configuratorClass);
            cfgMethod = cfgClz.getDeclaredMethod(targets.configuratorMethod, String.class);
            if (cfgMethod.getReturnType() != boolean.class && cfgMethod.getReturnType() != Boolean.class) {
                throw new NoSuchMethodException("configurator return not boolean");
            }
            cfgMethod.setAccessible(true);

            Class<?> trustClz = cl.loadClass(targets.trustClass);
            trustMethod = trustClz.getDeclaredMethod(
                    targets.trustMethod, int.class, String.class);
            if (trustMethod.getReturnType() != boolean.class && trustMethod.getReturnType() != Boolean.class) {
                throw new NoSuchMethodException("trust return not boolean");
            }
            trustMethod.setAccessible(true);

            if (targets.onGetRootMethod != null) {
                onGetRootMethod = findUniqueOnGetRoot(trustClz, targets.onGetRootMethod);
                if (onGetRootMethod == null) {
                    throw new NoSuchMethodException(
                            "onGetRoot '" + targets.onGetRootMethod + "' not uniquely bindable");
                }
                onGetRootMethod.setAccessible(true);
            }
        } catch (Throwable t) {
            log(Log.WARN, BridgeConfig.TAG,
                    "Spotify: method bind failed — hooks NOT installed: " + t);
            return;
        }

        List<XposedInterface.HookHandle> handles = new ArrayList<>(3);
        try {
            handles.add(hook(cfgMethod).intercept(chain -> {
                Object orig = chain.proceed();
                try {
                    if (Boolean.TRUE.equals(orig)) {
                        return orig;
                    }
                    String pkg = (String) chain.getArg(0);
                    if (BridgeConfig.CARPLUS_PACKAGE.equals(pkg)) {
                        return Boolean.TRUE;
                    }
                } catch (Throwable e) {
                    log(Log.WARN, BridgeConfig.TAG, "Spotify: configurator logic skipped: " + e);
                }
                return orig;
            }));

            handles.add(hook(trustMethod).intercept(chain -> {
                Object orig = chain.proceed();
                try {
                    if (Boolean.TRUE.equals(orig)) {
                        return orig;
                    }
                    int uid = (int) chain.getArg(0);
                    String pkg = (String) chain.getArg(1);
                    if (!BridgeConfig.CARPLUS_PACKAGE.equals(pkg)) {
                        return orig;
                    }
                    if (!uidOwnsPackage(uid, BridgeConfig.CARPLUS_PACKAGE)) {
                        return orig;
                    }
                    log(Log.INFO, BridgeConfig.TAG,
                            "Spotify: trusting verified Car+ MBS caller uid=" + uid);
                    return Boolean.TRUE;
                } catch (Throwable e) {
                    log(Log.WARN, BridgeConfig.TAG, "Spotify: trust logic skipped: " + e);
                    return orig;
                }
            }));

            if (onGetRootMethod != null) {
                handles.add(hook(onGetRootMethod).intercept(chain -> {
                    Object result = chain.proceed();
                    try {
                        String pkg = (String) chain.getArg(0);
                        if (!BridgeConfig.CARPLUS_PACKAGE.equals(pkg)) {
                            return result;
                        }
                        if (result == null) {
                            log(Log.WARN, BridgeConfig.TAG,
                                    "Spotify: onGetRoot null for Car+ — trust/configurator path");
                        } else {
                            log(Log.INFO, BridgeConfig.TAG,
                                    "Spotify: onGetRoot connected Car+ (BrowserRoot non-null)");
                        }
                    } catch (Throwable e) {
                        log(Log.WARN, BridgeConfig.TAG, "Spotify: onGetRoot diag error: " + e);
                    }
                    return result;
                }));
            }

            if (!spotifyHooksInstalled.compareAndSet(false, true)) {
                // Lost a race — roll back what we just installed.
                unhookAll(handles);
                return;
            }
            log(Log.INFO, BridgeConfig.TAG,
                    "Spotify: hooked " + targets.configuratorClass + "."
                            + targets.configuratorMethod + " + "
                            + targets.trustClass + "." + targets.trustMethod
                            + (onGetRootMethod != null
                            ? " + " + targets.onGetRootMethod + "(diag)"
                            : " (no onGetRoot diag)"));
        } catch (Throwable t) {
            unhookAll(handles);
            log(Log.WARN, BridgeConfig.TAG,
                    "Spotify: hook install aborted + rolled back — Spotify unchanged: " + t);
        }
    }

    private static void unhookAll(List<XposedInterface.HookHandle> handles) {
        for (int i = handles.size() - 1; i >= 0; i--) {
            try {
                handles.get(i).unhook();
            } catch (Throwable ignored) {
                // best-effort rollback
            }
        }
        handles.clear();
    }

    @Nullable
    private Method findUniqueOnGetRoot(Class<?> handler, String name) {
        Method found = null;
        int matches = 0;
        for (Method m : handler.getDeclaredMethods()) {
            if (!name.equals(m.getName())) {
                continue;
            }
            Class<?>[] pt = m.getParameterTypes();
            if (pt.length == 3
                    && pt[0] == String.class
                    && (pt[1] == int.class || pt[1] == Integer.TYPE)) {
                matches++;
                found = m;
            }
        }
        return matches == 1 ? found : null;
    }

    private boolean uidOwnsPackage(int uid, String expectedPkg) {
        try {
            Context ctx = currentApplication();
            if (ctx == null) {
                return false;
            }
            String[] pkgs = ctx.getPackageManager().getPackagesForUid(uid);
            if (pkgs == null) {
                return false;
            }
            for (String p : pkgs) {
                if (expectedPkg.equals(p)) {
                    return true;
                }
            }
            return false;
        } catch (Throwable t) {
            return false;
        }
    }

    /** Prefer PackageLoadedParam ApplicationInfo; fall back to PM / currentApplication. */
    @Nullable
    private File spotifyApkFile(PackageLoadedParam param) {
        try {
            ApplicationInfo ai = param.getApplicationInfo();
            if (ai != null && ai.sourceDir != null) {
                File f = new File(ai.sourceDir);
                if (f.isFile()) {
                    return f;
                }
            }
        } catch (Throwable ignored) {
        }
        try {
            Context ctx = currentApplication();
            if (ctx == null) {
                return null;
            }
            ApplicationInfo ai = ctx.getPackageManager()
                    .getApplicationInfo(BridgeConfig.SPOTIFY_PACKAGE, 0);
            if (ai == null || ai.sourceDir == null) {
                return null;
            }
            File f = new File(ai.sourceDir);
            return f.isFile() ? f : null;
        } catch (Throwable t) {
            return null;
        }
    }

    private void warnOnVersion(String pkg, String expected, boolean carPlus) {
        try {
            Context ctx = currentApplication();
            if (ctx == null) {
                log(Log.INFO, BridgeConfig.TAG,
                        pkg + " version check deferred (Application not ready)");
                return;
            }
            PackageInfo pi = ctx.getPackageManager().getPackageInfo(pkg, 0);
            String actual = pi != null ? pi.versionName : null;
            if (actual == null) {
                return;
            }
            if (expected.equals(actual) || actual.startsWith(expected)) {
                log(Log.INFO, BridgeConfig.TAG,
                        pkg + " version " + actual + " (matches " + expected + ")");
            } else if (carPlus) {
                log(Log.WARN, BridgeConfig.TAG,
                        pkg + " version " + actual + " != analysed " + expected
                                + " — Car+ hooks still attempted (stable names).");
            } else {
                log(Log.INFO, BridgeConfig.TAG,
                        pkg + " version " + actual
                                + " (golden " + expected
                                + ") — structural resolve, not pinned names.");
            }
        } catch (Throwable t) {
            log(Log.WARN, BridgeConfig.TAG, "version check failed for " + pkg + ": " + t);
        }
    }

    @Nullable
    private static Context currentApplication() {
        try {
            Class<?> at = Class.forName("android.app.ActivityThread");
            Object app = at.getMethod("currentApplication").invoke(null);
            return (Context) app;
        } catch (Throwable t) {
            return null;
        }
    }
}
