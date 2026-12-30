FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY nirl_omega ./nirl_omega
RUN pip install --no-cache-dir .[api]
USER nobody
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')"
CMD ["uvicorn", "nirl_omega.api:app", "--host", "0.0.0.0", "--port", "8000"]
