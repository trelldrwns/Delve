from fastapi import APIRouter
from sqlalchemy import text

from delve.db.session import engine

router = APIRouter()


@router.get("/health")
def health() -> dict:
    try:
        with engine.connect() as conn:
            conn.execute(text("select 1"))
        db = "up"
    except Exception:
        db = "down"
    return {"status": "ok" if db == "up" else "degraded", "db": db}
