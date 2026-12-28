# Serving layer: Streamlit dashboard (platform/dashboard/). Data and keys come from outside (env).
FROM python:3.12-slim-trixie
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
WORKDIR /app
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/* \
 && pip install "pip==26.3"
COPY platform/dashboard/requirements.txt .
RUN pip install -r requirements.txt
COPY platform/dashboard/*.py ./
COPY platform/dashboard/.streamlit ./.streamlit
RUN useradd --create-home --uid 1000 app
USER app
EXPOSE 8501
HEALTHCHECK --interval=10s --retries=10 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health')"
ENTRYPOINT ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
