FROM node:22-bookworm-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
RUN pip install --no-cache-dir "uv==0.13.14" \
 && useradd --create-home --uid 10001 cito
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY cito ./cito
COPY cases ./cases
COPY data ./data
COPY --from=web /src/cito/static ./cito/static
RUN uv sync --frozen --no-dev && chown -R cito:cito /app
USER cito
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["uv", "run", "cito", "serve", "--host", "0.0.0.0", "--port", "8000"]
