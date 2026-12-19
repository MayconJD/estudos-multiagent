FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Dependências primeiro, para aproveitar o cache de camadas
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

COPY src ./src
COPY config ./config
COPY docs ./docs
COPY data ./data
RUN uv sync --locked --no-dev

# A chave entra só em tempo de execução: docker run --env-file .env ...
RUN useradd --create-home app && mkdir -p runs results && chown -R app /app
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "triage.api:app", "--host", "0.0.0.0", "--port", "8000"]
