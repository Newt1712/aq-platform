# Stream-side Python jobs (platform/stream/: replayer). Data and keys come from outside (env).
# Same base and OS-update policy as the root Dockerfile.
FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && pip install "pip==26.3"
COPY platform/stream/requirements.txt .
RUN pip install -r requirements.txt
COPY platform/stream/*.py ./
RUN useradd --create-home --uid 1000 app && mkdir -p /state && chown app:app /state
USER app
ENTRYPOINT ["python", "replayer.py"]
CMD ["--help"]
