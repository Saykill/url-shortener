# Small official Python image, pinned to an exact version for reproducible builds.
FROM python:3.12.16-slim-trixie

# Links the image in GitHub Container Registry to its source repository.
LABEL org.opencontainers.image.source="https://github.com/Saykill/url-shortener" \
      org.opencontainers.image.description="URL shortener API - ESOF401 final assignment"

# No .pyc files, unbuffered stdout (logs appear immediately), no pip cache in the image.
# pip runs as root only at build time; the container is the app's own isolated system.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

# Unprivileged user to run the app (containers run as root by default).
RUN useradd --create-home --uid 10001 appuser

# Install dependencies first: this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app/ ./app/

USER appuser

EXPOSE 8000

# The image has no curl, so the health check uses Python's standard library.
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=2)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
