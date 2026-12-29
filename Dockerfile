FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RADAR_DB=/app/data/radar.sqlite

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pipeline pipeline
COPY app app
COPY assistant assistant
COPY docs docs
COPY data/radar.sqlite data/radar.sqlite

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
