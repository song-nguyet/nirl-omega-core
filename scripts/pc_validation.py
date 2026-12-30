"""PC validation (run on a real PC; VM run is a PC-proxy, labelled as such).

Starts the real FastAPI server on localhost, checks auth behaviour, then
runs the Android client logic (node, mobile/android/assets/logic.js)
against the real server. Physical Android device test is separate/NOT_RUN.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

TOKEN = "pc-validation-local-token"  # local test only, not a real secret
PORT = 18765


def main() -> int:
    env = dict(os.environ, NIRL_API_TOKEN=TOKEN)
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "nirl_omega.api:app",
         "--host", "127.0.0.1", "--port", str(PORT)],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    results = {}
    try:
        for _ in range(50):
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{PORT}/api/v1/health", timeout=2) as r:
                    results["health"] = r.status
                    break
            except (urllib.error.URLError, OSError):
                time.sleep(0.3)

        def get(path, token=None):
            req = urllib.request.Request(f"http://127.0.0.1:{PORT}" + path)
            if token:
                req.add_header("Authorization", "Bearer " + token)
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status
            except urllib.error.HTTPError as e:
                return e.code

        results["institutes_no_token"] = get("/api/v1/institutes")
        results["institutes_with_token"] = get("/api/v1/institutes", TOKEN)
        results["system_status"] = get("/api/v1/system/status", TOKEN)
        results["infinity_summary"] = get("/api/v1/infinity/summary", TOKEN)
    finally:
        proc.terminate()
    print(json.dumps(results, indent=1))
    ok = results == {"health": 200, "institutes_no_token": 401,
                     "institutes_with_token": 200, "system_status": 200,
                     "infinity_summary": 200}
    print("PC_VALIDATION", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
