"""Health route (EM-066): monitoring and checking a deployment.

Mounted twice (app/main.py): /api/health for monitoring and /api/v1/health per the
conventions, the same as the EB. It checks the database with a simple read on
public.users, with the rights of the API role. The answer never gives a detail: the
cause of a failure is only in the logs, without the database URL.
"""
import logging

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

HEALTH_QUERY = "select 1 from public.users limit 1"


class HealthResponse(BaseModel):
    status: str
    database: str


def database_is_reachable(db: Session = Depends(get_db)) -> bool:
    try:
        db.execute(text(HEALTH_QUERY))
    except Exception as exc:  # noqa: BLE001: any database error makes the health "error"
        logger.warning("health: database unreachable (%s)", type(exc).__name__)
        return False
    return True


@router.get("/health", response_model=HealthResponse)
def health(response: Response, database_ok: bool = Depends(database_is_reachable)) -> HealthResponse:
    if database_ok:
        return HealthResponse(status="ok", database="ok")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="error", database="error")
