# Bulk ingest jobs (platform/ingest/s3_bulk.py; firms_landing.py via --entrypoint python).
# Data and keys come from outside (volume + env).
# Same base and OS-update policy as the root Dockerfile.
FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AQP_DATA_DIR=/data
WORKDIR /app
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && pip install "pip==26.3"
COPY platform/ingest/requirements.txt .
RUN pip install -r requirements.txt
COPY platform/ingest/s3_bulk.py platform/ingest/firms_landing.py ./
RUN useradd --create-home --uid 1000 app
USER app
ENTRYPOINT ["python", "s3_bulk.py"]
CMD ["--help"]
