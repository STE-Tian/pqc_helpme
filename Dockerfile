FROM python:3.12.10-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir uv==0.6.17
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --frozen --no-dev
COPY migrations ./migrations
COPY alembic.ini ./
COPY scripts ./scripts
COPY config ./config
RUN useradd -u 1000 -m app && chmod +x scripts/*.sh
USER 1000:1000
ENV PATH="/app/.venv/bin:$PATH" DATA_DIR=/data PYTHONUNBUFFERED=1
ENTRYPOINT ["python","scripts/container.py"]
CMD ["alphapulse","worker"]
