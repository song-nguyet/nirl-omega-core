# Contributing

- Evidence before conclusions: every claim needs falsifiable conditions.
- Never fabricate results, tests, benchmarks or reviews. Absent hardware,
  credentials or tools are reported NOT_RUN with a reason.
- Original Neuralese repositories are read-only audit targets.
- Run `pytest -q`, `ruff check .`, `mypy nirl_omega`, `bandit -r nirl_omega`
  and `pip-audit` before submitting; report actual output.
- Small, reviewable changes. Separate implemented features from planned ones.
