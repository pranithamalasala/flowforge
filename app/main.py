from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.database import engine

app = FastAPI(title="FlowForge", version="0.1.0")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/ready")
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ready"}

from app.jobs import router
app.include_router(router)

from app.metrics import observe, metrics
app.middleware('http')(observe)
app.add_api_route('/metrics', metrics, include_in_schema=False)
