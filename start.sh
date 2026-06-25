#!/usr/bin/env bash
set -e

echo "=== Time Tracker App ==="

cd "$(dirname "$0")/backend"

if [ ! -d ".venv" ]; then
  echo "Erstelle virtuelle Umgebung..."
  python3 -m venv .venv
fi

source .venv/bin/activate

echo "Installiere Abhängigkeiten..."
pip install -r requirements.txt -q

echo ""
echo "Server startet auf http://localhost:8000"
echo "Strg+C zum Beenden."
echo ""

uvicorn main:app --host 0.0.0.0 --port 8000 --reload
