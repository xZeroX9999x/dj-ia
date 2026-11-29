package com.djia.app;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;
import android.os.PowerManager;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.View;
import android.view.WindowManager;
import android.webkit.WebSettings;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.net.Socket;

public class MainActivity extends Activity {
    // distinto del 8000 de Termux para que ambos puedan correr a la vez
    static final int PORT = 8765;
    static boolean started = false;
    static MainActivity current;
    WebView web;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        current = this;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        setContentView(makeWeb());
        show("DJ IA: iniciando… (la primera vez tarda un poco)");
        if (Build.VERSION.SDK_INT >= 33) requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 1);
        askNoBatteryLimit();
        Intent svc = new Intent(this, PlayService.class);
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(svc);
        else startService(svc);
        new Thread(this::boot).start();
    }

    WebView makeWeb() {
        web = new WebView(this) {
            // no avisar a la página de que se ocultó: si no, YouTube y los temporizadores se pausan en segundo plano
            @Override
            protected void onWindowVisibilityChanged(int visibility) {
                if (visibility != View.GONE) super.onWindowVisibilityChanged(View.VISIBLE);
            }
        };
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        // el reproductor de SoundCloud en móvil solo muestra "Play on SoundCloud / Listen in browser":
        // nos identificamos como Chrome de escritorio (misma versión de Chrome del teléfono)
        java.util.regex.Matcher chrome = java.util.regex.Pattern.compile("Chrome/[0-9.]+").matcher(s.getUserAgentString());
        s.setUserAgentString("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                + (chrome.find() ? chrome.group() : "Chrome/131.0.0.0") + " Safari/537.36");
        // oculta, Android baja la prioridad del renderer de la WebView y lo mata: así sigue con prioridad alta
        if (Build.VERSION.SDK_INT >= 26) web.setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT, false);
        web.setWebViewClient(new WebViewClient() {
            // si aun así muere el renderer, sin esto Android cierra la app entera: se crea otra WebView y se recarga
            @Override
            public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                view.destroy();
                setContentView(makeWeb());
                web.loadUrl("http://127.0.0.1:" + PORT + "/");
                return true;
            }
        });
        return web;
    }

    /** Pide quitar la optimización de batería: algunos fabricantes (Xiaomi, Samsung…) cierran la app en segundo plano igual. */
    void askNoBatteryLimit() {
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        if (Build.VERSION.SDK_INT < 23 || pm.isIgnoringBatteryOptimizations(getPackageName())) return;
        try {
            startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                    android.net.Uri.parse("package:" + getPackageName())));
        } catch (Exception ignored) { // algunos sistemas no tienen esa pantalla
        }
    }

    void boot() {
        try {
            synchronized (MainActivity.class) {
                if (!started) {
                    if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
                    Python.getInstance().getModule("android_main")
                            .callAttr("start", getFilesDir().getAbsolutePath(), PORT);
                    started = true;
                }
            }
            for (int i = 0; i < 600; i++) {
                try (Socket so = new Socket("127.0.0.1", PORT)) {
                    runOnUiThread(() -> web.loadUrl("http://127.0.0.1:" + PORT + "/"));
                    return;
                } catch (Exception e) {
                    Thread.sleep(100);
                }
            }
            runOnUiThread(() -> show("El servidor no arrancó en 60 s."));
        } catch (Throwable t) {
            runOnUiThread(() -> show("Error al iniciar:\n" + t));
        }
    }

    void show(String msg) {
        web.loadDataWithBaseURL(null, "<body style='background:#0a0818;color:#e8e6f5;font-family:sans-serif;padding:16px'><pre style='white-space:pre-wrap'>"
                + TextUtils.htmlEncode(msg) + "</pre></body>", "text/html", "utf-8", null);
    }

    /** Pulsa un botón de la interfaz (id "pause" o "next"); lo usan los botones de la notificación. */
    static void press(String id) {
        MainActivity a = current;
        if (a == null) return;
        a.runOnUiThread(() -> a.web.evaluateJavascript(
                "(b => b && b.click())(document.getElementById('" + id + "'))", null));
    }

    @Override
    public void onBackPressed() {
        // primero cierra el panel abierto (control de la TV); si no había, "atrás" no cierra la app: la música sigue
        web.evaluateJavascript("typeof tvBack == 'function' && tvBack()", v -> {
            if ("true".equals(v)) return;
            if (web.canGoBack()) web.goBack();
            else moveTaskToBack(true);
        });
    }
}
