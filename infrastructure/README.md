# Infrastructure

Local infrastructure is managed through Docker Compose.

Start PostgreSQL + PostGIS from the repository root:

```powershell
Copy-Item .env.example .env
# Edit .env and set a strong POSTGRES_PASSWORD.
docker compose -f infrastructure/docker-compose.yml up -d
```

The PostgreSQL 17 image stores its data in the named Docker volume `supplysentry_postgres_data`. The database port is bound to localhost only.

Initialization scripts in `db/init` run only when PostgreSQL initializes a new, empty data directory. If the named volume already contains a database, they are not re-run automatically.
