.PHONY: test lint typecheck security bench api
test:
	pytest -q
lint:
	ruff check .
typecheck:
	mypy nirl_omega
security:
	bandit -r nirl_omega -ll
	pip-audit
bench:
	python -m nirl_omega.benchmarks
api:
	uvicorn nirl_omega.api:app --host 127.0.0.1 --port 8000
