FROM python:3.12-slim
WORKDIR /app
COPY pipeline/requirements.txt pipeline/requirements.txt
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY . .
ENV PYTHONPATH=/app:/app/pipeline STORAGE_DIR=/data PYTHONUNBUFFERED=1
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
