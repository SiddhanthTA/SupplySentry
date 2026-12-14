# Development setup

## Prerequisites

- Windows 11
- Python 3.12
- Node.js and npm
- Git
- Docker Desktop using the WSL 2 backend

Keep the repository on the D: drive where practical. Docker Desktop's disk image location should also remain on D:.

## 1. Clone and enter the repository

```powershell
git clone https://github.com/SiddhanthTA/SupplySentry.git
cd SupplySentry
```

## 2. Start PostgreSQL + PostGIS

Copy the example environment file and edit the password:

```powershell
Copy-Item .env.example .env
notepad .env
```

Use a strong, unique local password. Do not commit `.env`.

Start the database from the repository root:

```powershell
docker compose -f infrastructure/docker-compose.yml up -d
docker compose -f infrastructure/docker-compose.yml ps
docker compose -f infrastructure/docker-compose.yml logs -f db
```

Verify PostgreSQL:

```powershell
docker compose -f infrastructure/docker-compose.yml exec db pg_isready -U supplysentry_app -d supplysentry
```

Verify PostGIS:

```powershell
docker compose -f infrastructure/docker-compose.yml exec db psql -U supplysentry_app -d supplysentry -c "SELECT PostGIS_Full_Version();"
```

Stop the service without deleting data:

```powershell
docker compose -f infrastructure/docker-compose.yml down
```

Do **not** use `docker compose down -v` unless you deliberately want to delete the database volume and all its data.

## 3. Backend

```powershell
cd backend
py -3.12 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

API health endpoint: http://127.0.0.1:8000/api/v1/health

Interactive API docs: http://127.0.0.1:8000/docs

Run tests with `pytest`.

## 4. Frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Vite will print the local development URL.

## Notes

- The initial API health endpoint reports application liveness only. Database readiness will be added with database integration.
- Database credentials are read from the local environment. Keep secrets out of source control.
- The Docker volume is managed by Docker Desktop. Do not manually move or edit its internal files.
