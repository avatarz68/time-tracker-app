FROM python:3.12-slim

WORKDIR /app

# System-Abhängigkeiten
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Python-Abhängigkeiten zuerst (Layer-Caching)
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Backend-Code
COPY backend/ ./backend/

# Frontend (statische Dateien)
COPY frontend/ ./frontend/

# Datenbank-Verzeichnis (wird als Volume gemountet)
RUN mkdir -p /app/data

WORKDIR /app/backend

EXPOSE 8000

ENV SECRET_KEY="change-this-in-production"
ENV DATABASE_PATH="/app/data/timetracker.db"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
