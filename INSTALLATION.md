# Time Tracker — Installationsanleitung

---

## 🐳 Docker-Installation (empfohlen)

Docker ist die einfachste Methode — kein Python, keine Abhängigkeiten manuell installieren.

### Voraussetzungen

```bash
# Docker & Docker Compose installieren (Ubuntu/Debian)
sudo apt update
sudo apt install docker.io docker-compose-plugin

# Prüfen
docker --version
docker compose version
```

> **Windows:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) installieren.

---

### Schritt 1 — Projektordner auf den Server übertragen

Den gesamten `Time Tracker App`-Ordner auf den Server kopieren (z. B. per SCP oder USB).

---

### Schritt 2 — Secret Key setzen

`docker-compose.yml` öffnen und den `SECRET_KEY` ändern:

```yaml
environment:
  - SECRET_KEY=mein-eigenes-sicheres-passwort-2026   # ← hier ändern
```

---

### Schritt 3 — Container starten

```bash
cd "Time Tracker App"
docker compose up -d
```

Beim ersten Start wird das Image automatisch gebaut (~1–2 Minuten).

```bash
# Status prüfen
docker compose ps

# Logs anzeigen
docker compose logs -f
```

→ App erreichbar unter `http://server-ip:8000`

---

### Schritt 4 — Admin anlegen

```bash
docker exec -it timetracker python -c "
import sys; sys.path.insert(0, '/app/backend')
from database import init_db, db
from auth import hash_password
init_db()
with db() as conn:
    conn.execute(
        \"INSERT OR REPLACE INTO users (email, name, password, role) VALUES (?,?,?,'admin')\",
        ('ihre@email.de', 'Ihr Name', hash_password('IhrPasswort'))
    )
print('Admin angelegt.')
"
```

Ersetzen Sie `ihre@email.de`, `Ihr Name` und `IhrPasswort` mit Ihren Daten.

---

### Nützliche Docker-Befehle

```bash
# App starten
docker compose up -d

# App stoppen
docker compose down

# App neu starten
docker compose restart

# Logs anzeigen
docker compose logs -f timetracker

# Image neu bauen (nach Update)
docker compose up -d --build

# Datenbank-Backup erstellen
docker cp timetracker:/app/data/timetracker.db ./backup_$(date +%Y%m%d).db
```

---

### Daten & Backup

Die SQLite-Datenbank liegt im Docker-Volume `timetracker_data` und überlebt Container-Neustarts automatisch.

```bash
# Backup erstellen
docker cp timetracker:/app/data/timetracker.db ./timetracker_backup.db

# Backup wiederherstellen
docker cp ./timetracker_backup.db timetracker:/app/data/timetracker.db
docker compose restart
```

---

### Mit Nginx (HTTPS, eigene Domain)

`docker-compose.yml` erweitern:

```yaml
services:
  timetracker:
    build: .
    container_name: timetracker
    expose:
      - "8000"           # nur intern, nicht mehr nach außen
    environment:
      - SECRET_KEY=sicheres-passwort
      - DATABASE_PATH=/app/data/timetracker.db
    volumes:
      - timetracker_data:/app/data
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/conf.d/default.conf:ro
      - /etc/letsencrypt:/etc/letsencrypt:ro
    depends_on:
      - timetracker
    restart: unless-stopped

volumes:
  timetracker_data:
```

`nginx.conf` erstellen:

```nginx
server {
    listen 80;
    server_name ihre-domain.de;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name ihre-domain.de;

    ssl_certificate     /etc/letsencrypt/live/ihre-domain.de/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/ihre-domain.de/privkey.pem;

    location / {
        proxy_pass       http://timetracker:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## Manuelle Installation (ohne Docker)

---

## Voraussetzungen

| Software | Version | Prüfen |
|----------|---------|--------|
| Python   | 3.10+   | `python3 --version` |
| pip      | aktuell | `pip --version` |

> **Windows-Server:** Python von [python.org](https://python.org) herunterladen — „Add to PATH" aktivieren.  
> **Linux/Ubuntu:** `sudo apt install python3 python3-pip python3-venv`

---

## 1. Dateien auf den Server übertragen

**Option A — Per USB / Direktkopie**  
Den Ordner `Time Tracker App` in das gewünschte Verzeichnis kopieren, z. B.:
- Windows: `C:\apps\timetracker\`
- Linux: `/opt/timetracker/`

**Option B — Per SCP (Linux/Mac → Server)**
```bash
scp -r "Time Tracker App" user@server-ip:/opt/timetracker
```

**Option C — Per Git (falls Repository vorhanden)**
```bash
git clone https://github.com/ihr-repo/timetracker.git /opt/timetracker
```

---

## 2. Abhängigkeiten installieren

```bash
cd /opt/timetracker/backend

# Virtuelle Python-Umgebung erstellen
python3 -m venv .venv

# Aktivieren
# Linux/Mac:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

# Pakete installieren
pip install -r requirements.txt
```

---

## 3. Ersten Admin-Benutzer anlegen

```bash
# Im Verzeichnis /opt/timetracker/backend (venv aktiv)
python create_admin.py
```

> Die Datei `create_admin.py` enthält Ihre Zugangsdaten (E-Mail, Name, Passwort).  
> **Nach der Einrichtung bitte löschen:**
> ```bash
> rm create_admin.py
> ```

---

## 4. App starten

### Schnellstart (Test / Entwicklung)

```bash
cd /opt/timetracker/backend
source .venv/bin/activate   # Linux
uvicorn main:app --host 0.0.0.0 --port 8000
```

→ App erreichbar unter `http://server-ip:8000`

---

### Dauerhaft laufen lassen (Linux — systemd)

**Service-Datei erstellen:**
```bash
sudo nano /etc/systemd/system/timetracker.service
```

**Inhalt:**
```ini
[Unit]
Description=Time Tracker App
After=network.target

[Service]
User=www-data
WorkingDirectory=/opt/timetracker/backend
ExecStart=/opt/timetracker/backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

**Service aktivieren und starten:**
```bash
sudo systemctl daemon-reload
sudo systemctl enable timetracker
sudo systemctl start timetracker

# Status prüfen:
sudo systemctl status timetracker
```

---

### Dauerhaft laufen lassen (Windows — Dienst)

```cmd
# Als Administrator ausführen:
cd C:\apps\timetracker\backend
.venv\Scripts\pip install pywin32

# Mit NSSM (empfohlen — https://nssm.cc/download):
nssm install TimeTracker "C:\apps\timetracker\backend\.venv\Scripts\uvicorn.exe" "main:app --host 0.0.0.0 --port 8000"
nssm set TimeTracker AppDirectory "C:\apps\timetracker\backend"
nssm start TimeTracker
```

---

## 5. Nginx als Reverse Proxy (empfohlen für Produktiv-Betrieb)

Nginx leitet Anfragen von Port 80/443 an die App weiter.

**Nginx installieren:**
```bash
sudo apt install nginx
```

**Konfiguration erstellen:**
```bash
sudo nano /etc/nginx/sites-available/timetracker
```

```nginx
server {
    listen 80;
    server_name ihre-domain.de;   # oder IP-Adresse

    location / {
        proxy_pass         http://127.0.0.1:8000;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/timetracker /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

→ App erreichbar unter `http://ihre-domain.de` (Port 80)

---

## 6. HTTPS einrichten (Let's Encrypt)

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d ihre-domain.de
```

Certbot aktualisiert Nginx automatisch. Danach ist die App unter `https://ihre-domain.de` erreichbar.

---

## 7. Sicherheits-Einstellungen

**Geheimen Schlüssel setzen** (wichtig für Produktiv-Betrieb):

```bash
# Linux — Umgebungsvariable setzen:
export SECRET_KEY="IhrSehrGeheimesPasswort123!"

# Oder in der systemd-Service-Datei unter [Service]:
Environment="SECRET_KEY=IhrSehrGeheimesPasswort123!"
```

**Firewall — nur Port 80/443 öffnen:**
```bash
sudo ufw allow 80
sudo ufw allow 443
sudo ufw enable
```

---

## 8. App aktualisieren

```bash
# Dateien ersetzen (Backup vorher empfohlen)
cp -r /opt/timetracker/backend/timetracker.db ~/backup_$(date +%Y%m%d).db

# Neue Dateien einspielen, dann:
cd /opt/timetracker/backend
source .venv/bin/activate
pip install -r requirements.txt

# Service neu starten
sudo systemctl restart timetracker
```

---

## Projektstruktur

```
timetracker/
├── backend/
│   ├── main.py           ← FastAPI-Server
│   ├── database.py       ← SQLite-Datenbankanbindung
│   ├── models.py         ← Datenmodelle
│   ├── auth.py           ← JWT-Authentifizierung
│   ├── requirements.txt  ← Python-Pakete
│   └── timetracker.db    ← Datenbank (wird automatisch erstellt)
├── frontend/
│   ├── index.html        ← Web-App
│   └── translations.js   ← Mehrsprachigkeit (8 Sprachen)
├── start.bat             ← Windows-Schnellstart
├── start.sh              ← Linux-Schnellstart
└── INSTALLATION.md       ← Diese Anleitung
```

---

## Häufige Probleme

| Problem | Lösung |
|---------|--------|
| `ModuleNotFoundError` | `pip install -r requirements.txt` erneut ausführen |
| Port 8000 belegt | `--port 8001` verwenden oder belegten Prozess beenden |
| „Permission denied" (Linux) | `chmod +x start.sh` oder als korrekter User starten |
| Datenbank leer nach Neustart | Prüfen ob `timetracker.db` im `backend/`-Ordner vorhanden |
| App nicht erreichbar | Firewall prüfen: Port 8000 oder 80 freigegeben? |

---

## Kurzübersicht (Schnellreferenz)

```bash
# 1. Installieren
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Admin anlegen
python create_admin.py && rm create_admin.py

# 3. Starten
uvicorn main:app --host 0.0.0.0 --port 8000

# 4. Browser öffnen
http://localhost:8000
```
