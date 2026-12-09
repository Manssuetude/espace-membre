import hmac
from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.services import scheduler

router = APIRouter()


def _require_cron_secret(authorization: Optional[str]) -> None:
    """Vercel sends `Authorization: Bearer $CRON_SECRET`. Closed when no secret is configured."""
    secret = settings.CRON_SECRET
    expected = f"Bearer {secret}" if secret else None
    if not expected or not authorization or not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")


# Vercel Cron calls with GET; POST is kept for manual triggers.
@router.api_route("/tick", methods=["GET", "POST"])
async def cron_tick(
    job: Optional[str] = Query(None, description="Run only this job (manual trigger)"),
    db: Session = Depends(get_db),
    authorization: Optional[str] = Header(None),
):
    """Run every registered scheduled job. Protected by CRON_SECRET, not user auth.

    Answers 500 when at least one job failed, so the failure shows in Vercel's cron logs,
    while the body still lists what every job did."""
    _require_cron_secret(authorization)
    try:
        outcomes = scheduler.run_jobs(db, only=job)
    except scheduler.UnknownJob:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown job")

    data = {name: asdict(outcome) for name, outcome in outcomes.items()}
    success = all(outcome.ok for outcome in outcomes.values())
    return JSONResponse(
        status_code=status.HTTP_200_OK if success else status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"success": success, "data": data},
    )
