# Team Desk's image: Python, uv, the locked dependencies, then the code.
#   docker build -t team-desk .
# compose.yaml builds it and runs two copies behind Caddy.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /bin/

# no dev dependencies (pytest); compile to bytecode for a
# faster start; copy from uv's cache (it is a mount)
ENV UV_NO_DEV=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app

# The dependencies first, from the lock file alone: this
# layer is reused until uv.lock changes
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project

# Then the code
COPY . /app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked

# Not root: a user of its own, who may write the outbox
# and the audit record (compose.yaml mounts a volume there)
RUN useradd --create-home desk && chown desk /app \
    && mkdir -p /var/lib/team-desk && chown desk /var/lib/team-desk
USER desk
ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000
# Is this copy up? /health answers without a token
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# Plain HTTP inside: Caddy in front ends HTTPS (app.py)
# (no access log: it would print every caller's address)
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
