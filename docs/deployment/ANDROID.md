# Android Integration

Android is a monitoring/control client, not an HPC replacement.
- Termux: `pkg install python`, clone the repo, `pip install -e .`,
  run `nirl-omega institutes|compute` and query the PC API over LAN/VPN
  with the Bearer token stored in Termux env, never committed.
- Native APK client: planned, not built in v2.0.0 (NOT_RUN on physical
  device). API-based remote control is available today via /api/v1/*.
