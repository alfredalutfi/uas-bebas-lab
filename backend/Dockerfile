FROM python:3.11-slim AS base
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .

# Dipakai Jenkins stage 2: docker build --target test ./backend
FROM base AS test
COPY tests ./tests
RUN python -m py_compile app.py tests/test_app.py \
 && python -m unittest discover -s tests -v

FROM base AS runtime
# Folder /data dibuat milik user non-root; named volume baru mewarisi kepemilikan ini.
RUN useradd --uid 10001 --no-create-home appuser \
 && mkdir /data && chown appuser /data
USER appuser
ENV DB_PATH=/data/lab_clearance.db
EXPOSE 5000
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s --retries=5 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:5000/health', timeout=2)"]
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "app:app"]
