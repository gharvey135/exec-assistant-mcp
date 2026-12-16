# Demo-mode image: runs the server over streamable HTTP against the synthetic week.
# No credentials are baked in or needed. Real mode is meant to run locally over stdio.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir . && useradd --create-home --uid 10001 app

USER app
EXPOSE 8000
CMD ["exec-assistant-mcp", "--demo", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8000"]
