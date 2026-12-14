FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    ZYRAX_PORT=8787

# Install Node.js 22 required by Pi Agent Runtime (no Chromium, no voice/audio libs)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    gnupg \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user and runtime directories early
RUN useradd -m -u 1000 zyrax \
    && mkdir -p /app/data/pi_sessions /app/data/uploads /app/logs \
    && chown -R zyrax:zyrax /app

WORKDIR /app

# Install backend-only Python dependencies
COPY requirements-backend.txt ./
RUN pip install --no-cache-dir -r requirements-backend.txt

# Install production Node dependencies (Pi CLI)
COPY --chown=zyrax:zyrax package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund && npm cache clean --force

# Copy backend source and production Pi configuration
COPY --chown=zyrax:zyrax src ./src
COPY --chown=zyrax:zyrax .pi ./.pi
COPY --chown=zyrax:zyrax data/settings.json ./data/settings.json

USER zyrax

EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health')" || exit 1

CMD ["sh", "-c", "exec uvicorn zyrax.api.app:app --host 0.0.0.0 --port ${ZYRAX_PORT:-8787}"]
