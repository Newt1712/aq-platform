# AQ Platform: air quality data pipeline. Two targets:
#   runtime  `aqp <stage> <step>`; data and secrets come from outside (volume + env), never from the image
#   test     `pytest`; data tests skip unless a data volume is mounted at /data
# Build:  docker build -t aqp .            docker build --target test -t aqp:test .
# Run:    docker compose run --rm pipeline transform qc      (see compose.yaml)

# Debian release pinned (trixie) so a rebuild never silently changes the OS major version.
FROM python:3.12-slim-trixie AS runtime
# pip of the base image (25.0.1) has 12 published advisories; 26.3 has none (OSV, 2026-11-27).
ARG PIP_VERSION=26.3
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AQP_DATA_DIR=/data \
    AQP_REPORTS_DIR=/app/reports
WORKDIR /app

# OS security updates from Debian (the base image lags behind them), then a patched pip.
# Rebuild with --pull to pick up new fixes:  docker compose build --pull
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && pip install "pip==${PIP_VERSION}"

# dependencies first: this layer is cached until requirements.txt changes
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps . \
 && rm -rf build src/*.egg-info \
 && useradd --create-home --uid 1000 app \
 && mkdir -p /data /app/reports \
 && chown app:app /data /app/reports
USER app
VOLUME ["/data"]
ENTRYPOINT ["aqp"]
CMD ["--help"]

FROM runtime AS test
USER root
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt
COPY tests ./tests
COPY docs ./docs
COPY reports ./reports
RUN chown -R app:app /app/reports
USER app
ENTRYPOINT ["python", "-m", "pytest", "-p", "no:cacheprovider"]
CMD ["-q"]
