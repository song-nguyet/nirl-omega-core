package org.nirl.omegacore;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * NIRL Omega Core research monitoring client.
 * Fullscreen WebView over bundled assets; no remote page is ever loaded.
 * Native bridge is a GET-only fallback for when fetch() is blocked by CORS
 * (server has no CORS middleware); it enforces the same rule as logic.js:
 * HTTPS always, HTTP only to private/localhost hosts with the LAN dev toggle.
 */
public class MainActivity extends Activity {
    private WebView web;

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);          // app-private localStorage (config/token)
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSavePassword(false);
        web.addJavascriptInterface(new Bridge(), "NirlBridge");
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v,
                    WebResourceRequest req) {
                // Only the bundled asset may load; block all navigation away.
                String u = req.getUrl().toString();
                return !u.startsWith("file:///android_asset/");
            }
        });
        web.loadUrl("file:///android_asset/index.html");
        setContentView(web);
    }

    @Override public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    static boolean isPrivateHost(String host) {
        if (host == null) return false;
        String h = host.toLowerCase().replace("[", "").replace("]", "");
        if (h.equals("localhost") || h.equals("::1") || h.endsWith(".local")) return true;
        String[] p = h.split("\\.");
        if (p.length != 4) return false;
        try {
            int a = Integer.parseInt(p[0]), c = Integer.parseInt(p[1]);
            Integer.parseInt(p[2]); Integer.parseInt(p[3]);
            if (a == 127 || a == 10) return true;
            if (a == 192 && c == 168) return true;
            if (a == 172 && c >= 16 && c <= 31) return true;
            if (a == 100 && c >= 64 && c <= 127) return true;   // CGNAT/Tailscale
            if (a == 169 && c == 254) return true;
        } catch (NumberFormatException e) { return false; }
        return false;
    }

    public static class Bridge {
        /** Synchronous GET; runs on the JS bridge thread, not the UI thread. */
        @JavascriptInterface
        public String httpGet(String url, String token, boolean allowLanHttp) {
            try {
                URL u = new URL(url);
                String scheme = u.getProtocol();
                if ("http".equals(scheme)) {
                    if (!allowLanHttp)
                        return err("HTTP bị chặn: chỉ HTTPS (bật toggle LAN dev cho localhost/LAN).");
                    if (!isPrivateHost(u.getHost()))
                        return err("HTTP chỉ được phép tới localhost/LAN/tailnet.");
                } else if (!"https".equals(scheme)) {
                    return err("Chỉ hỗ trợ https:// (hoặc http:// LAN khi bật toggle dev).");
                }
                if (u.getUserInfo() != null) return err("Không nhúng credentials vào URL.");
                HttpURLConnection conn = (HttpURLConnection) u.openConnection();
                conn.setRequestMethod("GET");
                conn.setConnectTimeout(10000);
                conn.setReadTimeout(15000);
                conn.setInstanceFollowRedirects(false);
                conn.setRequestProperty("Accept", "application/json");
                if (token != null && !token.trim().isEmpty())
                    conn.setRequestProperty("Authorization", "Bearer " + token.trim());
                int status = conn.getResponseCode();
                InputStream in = status >= 400 ? conn.getErrorStream()
                                               : conn.getInputStream();
                String body = "";
                if (in != null) {
                    ByteArrayOutputStream buf = new ByteArrayOutputStream();
                    byte[] chunk = new byte[8192];
                    int n, total = 0;
                    while ((n = in.read(chunk)) > 0) {
                        total += n;
                        if (total > 2_000_000) { in.close(); return err("Response >2MB, đã huỷ."); }
                        buf.write(chunk, 0, n);
                    }
                    in.close();
                    body = buf.toString(StandardCharsets.UTF_8.name());
                }
                conn.disconnect();
                return new JSONObject().put("status", status).put("body", body).toString();
            } catch (Exception e) {
                return err("Lỗi mạng: " + e.getClass().getSimpleName()
                        + (e.getMessage() != null ? " " + e.getMessage() : ""));
            }
        }

        private String err(String msg) {
            try { return new JSONObject().put("error", msg).toString(); }
            catch (Exception e) { return "{\"error\":\"bridge error\"}"; }
        }
    }
}
