"use strict";
/* Node tests for assets/logic.js: URL/auth rules + live fetch against a
   local mock implementing the api.py contract (health public, rest Bearer).
   Run: node tests/logic.test.js   (exit 0 = all pass) */
const assert = require("assert");
const http = require("http");
const NIRL = require("../assets/logic.js");

let passed = 0;
function t(name, fn) { fn(); passed++; console.log("ok -", name); }
async function ta(name, fn) { await fn(); passed++; console.log("ok -", name); }

(async () => {
  t("private hosts", () => {
    for (const h of ["localhost", "127.0.0.1", "10.0.0.5", "192.168.1.10",
                     "172.16.0.1", "172.31.255.1", "100.64.0.1", "100.100.1.2",
                     "::1", "my-pc.local", "169.254.1.1"])
      assert.strictEqual(NIRL.isPrivateHost(h), true, h);
    for (const h of ["8.8.8.8", "172.32.0.1", "192.169.0.1", "100.128.0.1",
                     "example.com", "1.1.1.1", ""])
      assert.strictEqual(NIRL.isPrivateHost(h), false, h);
  });
  t("https accepted, trailing slash stripped", () => {
    const v = NIRL.validateBaseUrl("https://api.example.com:8443/", false);
    assert.deepStrictEqual([v.ok, v.base], [true, "https://api.example.com:8443"]);
  });
  t("http public blocked even with LAN toggle", () => {
    assert.strictEqual(NIRL.validateBaseUrl("http://example.com", true).ok, false);
    assert.strictEqual(NIRL.validateBaseUrl("http://8.8.8.8:8000", true).ok, false);
  });
  t("http LAN blocked without toggle, allowed with", () => {
    assert.strictEqual(NIRL.validateBaseUrl("http://192.168.1.10:8000", false).ok, false);
    const v = NIRL.validateBaseUrl("http://192.168.1.10:8000", true);
    assert.strictEqual(v.ok, true); assert.strictEqual(v.isPrivate, true);
    assert.strictEqual(NIRL.validateBaseUrl("http://localhost:8000", true).ok, true);
    assert.strictEqual(NIRL.validateBaseUrl("http://100.100.1.2:8000", true).ok, true);
  });
  t("bad inputs rejected", () => {
    for (const s of ["", "  ", "not a url", "ftp://x.com", "javascript:alert(1)",
                     "https://user:pass@x.com", "https://x.com/?a=1", "https://x.com/#f"])
      assert.strictEqual(NIRL.validateBaseUrl(s, true).ok, false, JSON.stringify(s));
  });
  t("buildUrl + path guard", () => {
    assert.strictEqual(NIRL.buildUrl("https://x.com/", "/api/v1/health"),
                       "https://x.com/api/v1/health");
    assert.throws(() => NIRL.buildUrl("https://x.com", "/etc/passwd"));
    assert.throws(() => NIRL.buildUrl("https://x.com", "/api/v1/../secret"));
  });
  t("authHeaders: bearer only when token present, trimmed", () => {
    assert.deepStrictEqual(NIRL.authHeaders(""), { Accept: "application/json" });
    assert.strictEqual(NIRL.authHeaders("  abc ").Authorization, "Bearer abc");
  });
  t("summarize", () => {
    assert.strictEqual(NIRL.summarize({ count: 31 }), "31 mục");
    assert.strictEqual(NIRL.summarize({ hypotheses: [1, 2] }), "2 hypotheses");
    assert.strictEqual(NIRL.summarize({ status: "ok" }), "status=ok");
  });

  // Mock server implementing the api.py auth contract.
  const seen = [];
  const server = http.createServer((req, res) => {
    seen.push({ url: req.url, auth: req.headers.authorization || null });
    const json = (code, obj) => { res.writeHead(code,
      { "Content-Type": "application/json" }); res.end(JSON.stringify(obj)); };
    if (req.url === "/api/v1/health")
      return json(200, { status: "ok", version: "test", auth_configured: true });
    if (req.headers.authorization !== "Bearer test-token-123")
      return json(401, { detail: "invalid or missing bearer token" });
    if (req.url === "/api/v1/institutes")
      return json(200, { count: 2, institutes: [{ id: "a" }, { id: "b" }] });
    if (req.url === "/api/v1/system/status")
      return json(200, { version: "test", auth_configured: true });
    if (req.url === "/api/v1/hypotheses") return json(200, { hypotheses: [] });
    if (req.url === "/api/v1/evidence") return json(200, { evidence: [{ id: 1 }] });
    return json(404, { detail: "not found" });
  });
  await new Promise(r => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    await ta("E2E health public, no token sent", async () => {
      const r = await NIRL.apiGet({ base, path: "/api/v1/health", token: "",
                                    allowLanHttp: true });
      assert.deepStrictEqual([r.ok, r.status, r.via, r.data.status],
                             [true, 200, "fetch", "ok"]);
      assert.strictEqual(seen.at(-1).auth, null);
    });
    await ta("E2E institutes 401 without token, 200 with Bearer", async () => {
      let r = await NIRL.apiGet({ base, path: "/api/v1/institutes", token: "",
                                  allowLanHttp: true });
      assert.deepStrictEqual([r.ok, r.status], [false, 401]);
      r = await NIRL.apiGet({ base, path: "/api/v1/institutes",
                              token: "test-token-123", allowLanHttp: true });
      assert.deepStrictEqual([r.ok, r.data.count], [true, 2]);
      assert.strictEqual(seen.at(-1).auth, "Bearer test-token-123");
    });
    await ta("E2E system/status + hypotheses + evidence", async () => {
      for (const p of ["/api/v1/system/status", "/api/v1/hypotheses", "/api/v1/evidence"]) {
        const r = await NIRL.apiGet({ base, path: p, token: "test-token-123",
                                      allowLanHttp: true });
        assert.strictEqual(r.ok, true, p);
      }
    });
    await ta("E2E http LAN refused when toggle off (no request made)", async () => {
      const before = seen.length;
      const r = await NIRL.apiGet({ base, path: "/api/v1/health", token: "",
                                    allowLanHttp: false });
      assert.strictEqual(r.ok, false); assert.strictEqual(r.via, "validation");
      assert.strictEqual(seen.length, before);
    });
    await ta("fetch failure falls back to bridge", async () => {
      const bridge = { httpGet: (url, token, lan) => JSON.stringify(
        { status: 200, body: JSON.stringify({ status: "ok", url, token, lan }) }) };
      const r = await NIRL.apiGet({ base: "https://api.example.com",
        path: "/api/v1/health", token: "tk", allowLanHttp: false, bridge,
        fetchImpl: async () => { throw new TypeError("Failed to fetch"); } });
      assert.deepStrictEqual([r.ok, r.via, r.data.token, r.data.lan],
                             [true, "bridge", "tk", false]);
    });
  } finally { server.close(); }
  console.log(`\nALL ${passed} TESTS PASS`);
})().catch(e => { console.error("FAIL:", e); process.exit(1); });
