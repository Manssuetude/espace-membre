from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db
from app.dependencies import get_current_user
from app.core.config import settings
from app.schemas.award import NominateRequest, VoteRequest
from app.schemas.common import APIResponse
from app.services.award_service import AwardService
from app.services.member_session_service import MemberSessionService

# Member side of the Awards only: proposals, vote, palmarès. The organization (calendar, prizes,
# finalists, ceremony, publication) is in the Espace Bureau since EM-026.
router = APIRouter()


@router.get("/categories", response_model=APIResponse)
async def get_categories(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Award categories of the edition in progress with their computed phase, the member's own proposals and vote,
    and the finalists once the vote is open. Categories still awaiting the nomination window are hidden; during
    the teasing, a category not yet revealed only gives its number and reveal date."""
    categories = AwardService(db).get_categories(user_id=str(current_user.id))
    return APIResponse(success=True, data=[c.model_dump() for c in categories])


@router.get("/palmares", response_model=APIResponse)
async def get_palmares(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Published prizes of every edition, most recent first, with their year and winners.
    /categories, the nominations and the vote only cover the edition in progress."""
    return APIResponse(success=True, data=[c.model_dump() for c in AwardService(db).get_palmares()])


@router.get("/categories/{category_id}", response_model=APIResponse)
async def get_category(
    category_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    category = AwardService(db).get_category(category_id, user_id=str(current_user.id))
    if not category:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Catégorie introuvable")
    return APIResponse(success=True, data=category.model_dump())


@router.post("/categories/{category_id}/nominations", response_model=APIResponse)
async def nominate(
    category_id: str,
    data: NominateRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Propose (or replace) your candidate for a category, while nominations are open."""
    service = AwardService(db)
    category = service.nominate(category_id, data, str(current_user.id))
    return APIResponse(success=True, data=category.model_dump(), message="Proposition enregistrée")


@router.delete("/categories/{category_id}/nominations/{nominee_id}", response_model=APIResponse)
async def remove_nomination(
    category_id: str,
    nominee_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Withdraw one of your own proposals for a category, while nominations are open."""
    service = AwardService(db)
    category = service.remove_nomination(category_id, nominee_id, str(current_user.id))
    return APIResponse(success=True, data=category.model_dump(), message="Proposition retirée")


@router.post("/categories/{category_id}/vote", response_model=APIResponse)
async def vote(
    category_id: str,
    data: VoteRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Cast a vote for a candidate in a category, once voting is open."""
    service = AwardService(db)
    category = service.vote(category_id, data, str(current_user.id))
    return APIResponse(success=True, data=category.model_dump(), message="Vote enregistré")


@router.get("/settings", response_model=APIResponse)
async def get_settings(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Get the edition year, teasing/nomination/vote windows, ceremony session and email mode."""
    service = AwardService(db)
    return APIResponse(success=True, data=service.get_settings().model_dump())


# Vercel Cron calls with GET; POST kept for manual triggers.
@router.api_route("/cron/tick", methods=["GET", "POST"], response_model=APIResponse)
async def cron_tick(
    db: Session = Depends(get_db),
    authorization: Optional[str] = Header(None),
):
    """Vercel Cron entrypoint: sends the teasing/nominations-open/vote-open emails (once each) and the J-1
    vote-closing reminder, all gated by email_mode. Also deletes the member sessions ended for more
    than SESSION_RETENTION_DAYS (EM-008). Protected by CRON_SECRET, not user auth."""
    expected = f"Bearer {settings.CRON_SECRET}" if settings.CRON_SECRET else None
    if not expected or authorization != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")

    # The only cron of the EM (vercel.json) also cleans the member sessions (EM-008).
    purged = MemberSessionService(db).purge_ended()

    service = AwardService(db)
    result = service.run_cron_tick()
    return APIResponse(success=True, data={**result, "member_sessions_purged": purged})


@router.api_route("/cron/reminder", methods=["GET", "POST"], response_model=APIResponse)
async def cron_reminder_alias(
    db: Session = Depends(get_db),
    authorization: Optional[str] = Header(None),
):
    """Deprecated alias of /cron/tick, kept only so the live Vercel cron (not yet redeployed) doesn't 404."""
    return await cron_tick(db=db, authorization=authorization)
