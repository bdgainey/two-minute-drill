FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 drill \
    && useradd --uid 10001 --gid drill --no-create-home drill \
    && mkdir -p /app/instance \
    && chown drill:drill /app/instance

COPY app.py rarity.py ./
COPY drill ./drill
COPY static ./static
COPY templates ./templates
COPY data ./data
COPY scripts/start.sh scripts/container_health.py ./scripts/

USER drill
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=4s --start-period=25s --retries=3 CMD ["python", "scripts/container_health.py"]
CMD ["sh", "scripts/start.sh"]
