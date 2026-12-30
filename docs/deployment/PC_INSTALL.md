# PC Installation (Linux/Windows)

```sh
git clone https://github.com/song-nguyet/nirl-omega-core.git
cd nirl-omega-core
python -m venv .venv
# Linux: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev,api]"
pytest -q
nirl-omega institutes
uvicorn nirl_omega.api:app --host 127.0.0.1 --port 8000
```

Docker: `docker compose up --build` (not executed on the build VM, which
has no Docker daemon - NOT_RUN there; CI builds the image).
Rust: planned only; no cargo toolchain on the build VM.
