FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# tzdata makes the TZ environment variable apply to log timestamps.
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
COPY sidecar ./sidecar
RUN pip install .
USER 568:568
EXPOSE 8787
# Reads the same configuration as the server, so a changed port is followed.
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD ["barnaclarr", "health"]
ENTRYPOINT ["barnaclarr"]
CMD ["serve"]
