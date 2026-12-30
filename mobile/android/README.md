# mobile/android — NIRL Omega Core Android client

Research monitoring client (read-only GET) for the NIRL Omega Core API
(`nirl_omega/api.py`). Package `org.nirl.omegacore`, version 1.0 (code 1),
minSdk 26, targetSdk 35. Fullscreen WebView over bundled assets; no remote
page is ever loaded and navigation away from the bundled asset is blocked.

## Use

1. Install `nirl-omega-core.apk` (debug-signed; sideload).
2. Enter the API base URL and your `NIRL_API_TOKEN`, tap **Lưu cấu hình**.
   Config/token are stored only in app-private WebView localStorage on the
   device — never hardcoded, never sent anywhere except as
   `Authorization: Bearer <token>` to the base URL you entered.
3. Buttons call `GET /api/v1/health` (public), `/system/status`,
   `/institutes`, `/hypotheses`, `/evidence`, `/projects`, `/experiments`,
   `/reviews`, `/benchmarks`, `/infinity/summary` and show the JSON.

## Security rules (enforced in `assets/logic.js` AND the native bridge)

- **HTTPS required.** HTTP is allowed only when the user explicitly enables
  the clearly-labelled **LAN dev (HTTP)** toggle AND the host is
  localhost / RFC1918 / CGNAT-Tailscale (100.64/10) / link-local / `*.local`.
  HTTP to a public host is always blocked.
- No credentials, query or fragment in the base URL; token only in the
  `Authorization` header, never in a URL.
- `fetch()` is primary; if it fails (e.g. CORS — the FastAPI app has no CORS
  middleware and the WebView origin is `file://`), the app falls back to a
  native GET-only bridge enforcing the same HTTPS/LAN rule, no redirects,
  10s/15s timeouts, 2MB response cap.
- Honest limits: the token is stored as plaintext in app-private storage
  (rooted/lost device = token exposed; use a per-device token and revoke
  when needed). The manifest sets `usesCleartextTraffic=true` solely so the
  LAN-dev toggle can work; the app-level rules above are the gate.
  `allowBackup=false`.

## Build (no Gradle)

```sh
./build.sh   # aapt2 compile/link + javac + d8 + zipalign + apksigner
```

Needs JDK 17 + Android build-tools + a platform `android.jar`; paths default
to `$HOME/android-sdk/...` and can be overridden with `JAVA_HOME`,
`ANDROID_BUILD_TOOLS`, `ANDROID_JAR`. `debug.keystore` is generated on first
build and must **never be committed** (see `.gitignore`, which also excludes
`build/` and `*.apk`).

## Tests

```sh
node tests/logic.test.js
```

13 tests: private-host classification, HTTPS/LAN validation, auth headers,
plus live `fetch` E2E against a local mock implementing the `api.py` auth
contract (health public; 401 without token; 200 with Bearer; HTTP LAN
refused with the toggle off; bridge fallback). Physical-device test:
**NOT_RUN** (no device access from the build VM).
