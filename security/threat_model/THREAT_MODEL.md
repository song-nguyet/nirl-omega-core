# Threat Model

Assets: evidence integrity, credentials, original repositories (read-only),
compute resources, research conclusions.
Threats: prompt injection via external documents, malicious datasets,
tool abuse by agents, credential leakage, dependency compromise,
unauthorized repository writes, evidence manipulation, resource exhaustion.
Controls: least privilege, tool allowlists, human approval gates, env-only
secrets with stripping before execution, dry-run by default, no arbitrary
shell, append-only signed ledger with tamper detection, RBAC + audit logs,
dependency scanning in CI. External/AI content is untrusted data.
Residual: local hash chain is not tamper-proof without external anchoring;
process isolation is not a complete sandbox.
