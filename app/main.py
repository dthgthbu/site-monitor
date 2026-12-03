from fastapi import FastAPI

app = FastAPI(
    title="Site Monitor",
    description="Website availability monitoring service",
    version="0.1.0",
)


@app.get("/health")
async def health_check():
    return {"status": "ok"}
