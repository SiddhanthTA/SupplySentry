from fastapi import FastAPI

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


@app.get("/api/v1/health", tags=["system"])
async def health() -> dict[str, str]:
    """Report API process liveness; database readiness is checked separately later."""
    return {"status": "ok"}
