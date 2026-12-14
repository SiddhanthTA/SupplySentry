# SupplySentry

AI-assisted maritime supply-chain disruption monitoring, company-specific exposure assessment, and evidence-based decision support for EV automotive supply chains.

## Project status

SupplySentry 2.0 is a clean rebuild. The initial repository foundation is being established before feature implementation.

## Scope

- Maritime sea freight from East Asia to Europe.
- Primary route: Suez Canal; alternative scenario: Cape of Good Hope.
- Focus materials: lithium, nickel, cobalt, graphite, copper, and rare-earth magnet materials.
- Separate shipment exposure from material or supplier intelligence.
- Human analysts make final decisions; the system does not book or reroute shipments automatically.

## Architecture

- **Frontend:** React, TypeScript, and Vite.
- **Backend:** Python 3.12 and FastAPI.
- **Database:** PostgreSQL with PostGIS, run through Docker Compose.
- **Workflow:** Five focused agents coordinated by an orchestration layer. The controller is infrastructure, not a sixth agent.

## Repository layout

- `backend/`: API, application services, domain logic, database access, and tests.
- `frontend/`: web application.
- `infrastructure/`: local Docker Compose and database initialization.
- `docs/`: architecture, decisions, and development notes.

See [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for setup instructions. Do not commit real credentials, local `.env` files, database volumes, or collected private data.
