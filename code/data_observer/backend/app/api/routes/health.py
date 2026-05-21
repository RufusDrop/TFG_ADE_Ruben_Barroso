from fastapi import APIRouter

from app.core.db import get_conn

router = APIRouter()


@router.get("/health")
def healthcheck() -> dict[str, str]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1;")
            cur.fetchone()
    return {"status": "ok"}
