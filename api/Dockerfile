# Small official Python base image (3.9 is past end of life)
FROM python:3.12-slim

# Don't write .pyc files; flush logs straight to `docker logs`
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first so this layer is cached until requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Run as an unprivileged user instead of root
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 5000

# Container-level health check (python is already in the image; curl is not)
HEALTHCHECK --interval=10s --timeout=10s --start-period=30s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/health', timeout=2)"

# Production WSGI server instead of Flask's development server
CMD ["gunicorn", "--workers", "2", "--bind", "0.0.0.0:5000", "--access-logfile", "-", "app:app"]
