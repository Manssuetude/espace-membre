from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.services.calendar_service import CalendarService

router = APIRouter()


def _public_base(request: Request) -> str:
    """The address calendar apps must use: the backend's own public URL."""
    return str(request.base_url).rstrip("/")


@router.get("/subscription", response_model=APIResponse)
async def get_subscription(request: Request, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """The logged in person's private calendar link (https and webcal). Anyone with the link can read the
    feed, so keep it private; rotate it if it leaks."""
    service = CalendarService(db)
    token = service.get_or_create_token(current_user)
    return APIResponse(success=True, data=service.urls(token, _public_base(request)))


@router.post("/subscription/rotate", response_model=APIResponse)
async def rotate_subscription(request: Request, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Replace the link by a new one. The previous link stops working at once."""
    service = CalendarService(db)
    token = service.rotate_token(current_user)
    return APIResponse(success=True, data=service.urls(token, _public_base(request)), message="Nouveau lien généré")


@router.get("/feed/{token}.ics")
async def calendar_feed(token: str, db: Session = Depends(get_db)):
    """The iCalendar feed behind a private link: séances and deadlines. No login, the token is the key."""
    service = CalendarService(db)
    user = service.find_user(token)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calendrier introuvable")
    return Response(
        content=service.feed(user),
        media_type="text/calendar; charset=utf-8",
        headers={"Cache-Control": "private, max-age=900"},
    )
