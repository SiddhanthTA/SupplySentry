from fastapi import FastAPI

from app.api.routes.health import router as health_router

app = FastAPI(
    title="SupplySentry API",
    description="Maritime supply-chain disruption intelligence and decision support.",
    version="0.1.0",
)


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {
        "application": "SupplySentry",
        "status": "running",
        "message": "SupplySentry API foundation is online.",
    }


app.include_router(health_router, prefix="/api/v1")
