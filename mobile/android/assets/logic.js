"use strict";
/* NIRL Omega Core client logic (pure, node-testable).
   Security rules:
   - Base URL must be https://, EXCEPT http:// to a private/localhost host
     when the user explicitly enables the LAN dev toggle.
   - No credentials, query or fragment in the base URL.
   - Token is only sent as "Authorization: Bearer <token>", never in a URL. */

function isPrivateHost(hostname) {
  if (!hostname) return false;
  var h = String(hostname).toLowerCase().replace(/^\[|\]$/g, "");
  if (h === "localhost" || h === "::1" || h.endsWith(".local")) return true;
  var m = h.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (!m) return false;
  var a = +m[1], b = +m[2];
  if (a === 127 || a === 10) return true;                    // loopback, RFC1918
  if (a === 192 && b === 168) return true;                   // RFC1918
  if (a === 172 && b >= 16 && b <= 31) return true;          // RFC1918
  if (a === 100 && b >= 64 && b <= 127) return true;         // CGNAT / Tailscale
  if (a === 169 && b === 254) return true;                   // link-local
  return false;
}

function validateBaseUrl(input, allowLanHttp) {
  var raw = String(input == null ? "" : input).trim();
  if (!raw) return { ok: false, error: "Chưa nhập API base URL." };
  var u;
  try { u = new URL(raw); } catch (e) {
    return { ok: false, error: "URL không hợp lệ (cần dạng https://host[:port])." };
  }
  if (u.username || u.password)
    return { ok: false, error: "Không nhúng user:password vào URL; dùng ô Token." };
  if (u.search || u.hash)
    return { ok: false, error: "Base URL không được chứa ?query hoặc #fragment." };
  if (u.protocol === "https:") { /* always allowed */ }
  else if (u.protocol === "http:") {
    if (!allowLanHttp)
      return { ok: false, error: "HTTP bị chặn: chỉ HTTPS. Bật toggle 'LAN dev (HTTP)' nếu đây là server localhost/LAN của bạn." };
    if (!isPrivateHost(u.hostname))
      return { ok: false, error: "HTTP chỉ được phép tới localhost/LAN/tailnet, không tới host public: " + u.hostname };
  } else {
    return { ok: false, error: "Chỉ hỗ trợ https:// (hoặc http:// LAN khi bật toggle dev)." };
  }
  var path = u.pathname.replace(/\/+$/, "");
  return { ok: true, base: u.protocol + "//" + u.host + path,
           scheme: u.protocol, host: u.hostname, isPrivate: isPrivateHost(u.hostname) };
}

function buildUrl(base, path) {
  if (!/^\/api\/v1\/[a-z0-9/_-]+$/i.test(path))
    throw new Error("Đường dẫn API không hợp lệ: " + path);
  return base.replace(/\/+$/, "") + path;
}

function authHeaders(token) {
  var h = { "Accept": "application/json" };
  var t = String(token == null ? "" : token).trim();
  if (t) h["Authorization"] = "Bearer " + t;
  return h;
}

/* GET JSON. Primary: fetch(). Fallback (fetch throws, e.g. CORS from the
   file:// WebView origin against a server without CORS): native bridge
   httpGet(url, token, allowLan) -> JSON string {status, body|error}.
   The bridge enforces the same HTTPS/LAN rule natively. */
async function apiGet(opts) {
  var v = validateBaseUrl(opts.base, !!opts.allowLanHttp);
  if (!v.ok) return { ok: false, status: 0, error: v.error, via: "validation" };
  var url = buildUrl(v.base, opts.path);
  var headers = authHeaders(opts.token);
  var fetchImpl = opts.fetchImpl || (typeof fetch !== "undefined" ? fetch : null);
  if (fetchImpl) {
    try {
      var res = await fetchImpl(url, { method: "GET", headers: headers });
      var text = await res.text();
      return parseResult(res.status, text, "fetch");
    } catch (e) {
      if (!opts.bridge) return { ok: false, status: 0, via: "fetch",
        error: "fetch lỗi mạng/CORS: " + (e && e.message ? e.message : e) };
      /* fall through to bridge */
    }
  }
  if (opts.bridge) {
    try {
      var raw = opts.bridge.httpGet(url, String(opts.token || "").trim(),
                                    !!opts.allowLanHttp);
      var r = JSON.parse(raw);
      if (r.error) return { ok: false, status: 0, via: "bridge", error: r.error };
      return parseResult(r.status, r.body || "", "bridge");
    } catch (e2) {
      return { ok: false, status: 0, via: "bridge",
               error: "Native bridge lỗi: " + (e2 && e2.message ? e2.message : e2) };
    }
  }
  return { ok: false, status: 0, via: "none", error: "Không có fetch lẫn bridge." };
}

function parseResult(status, text, via) {
  var data = null;
  try { data = JSON.parse(text); } catch (e) { /* keep null */ }
  if (status >= 200 && status < 300)
    return { ok: true, status: status, via: via, data: data, text: text };
  var detail = (data && (data.detail || data.error)) || text.slice(0, 200);
  return { ok: false, status: status, via: via, data: data,
           error: "HTTP " + status + ": " + detail };
}

/* Short human summary of a list payload for the UI header line. */
function summarize(data) {
  if (!data || typeof data !== "object") return "";
  if (typeof data.count === "number") return data.count + " mục";
  for (var k of ["institutes", "hypotheses", "evidence", "projects",
                 "experiments", "reviews", "agents", "datasets", "models"]) {
    if (Array.isArray(data[k])) return data[k].length + " " + k;
  }
  if (data.status) return "status=" + data.status;
  return "";
}

var NIRL = { isPrivateHost: isPrivateHost, validateBaseUrl: validateBaseUrl,
             buildUrl: buildUrl, authHeaders: authHeaders, apiGet: apiGet,
             parseResult: parseResult, summarize: summarize };
if (typeof module !== "undefined" && module.exports) module.exports = NIRL;
if (typeof window !== "undefined") window.NIRL = NIRL;
