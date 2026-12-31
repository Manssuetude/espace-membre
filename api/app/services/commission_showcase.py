"""Showcase of a commission (EB-024): what it does, its Drive links and its objectives.

The EB writes them in bureau.commission_showcases and bureau.commission_objectives; em_api
reads them only through bureau.v_vitrines_commissions and bureau.v_objectifs_commissions,
which list active commissions. Each query runs in a savepoint: without the views (local or
test database without the EB schemas), the showcase is empty and the page still works.
"""
import logging
from typing import Any, List

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.schemas.commission_showcase import CommissionShowcase, ShowcaseMedia, ShowcaseObjective

logger = logging.getLogger(__name__)

SHOWCASE_SQL = text(
    "SELECT activities, media FROM bureau.v_vitrines_commissions WHERE commission_id = CAST(:id AS uuid)"
)
OBJECTIVES_SQL = text(
    "SELECT id, year, title, status FROM bureau.v_objectifs_commissions "
    "WHERE commission_id = CAST(:id AS uuid) ORDER BY year DESC, title"
)


def _media(raw: Any) -> List[ShowcaseMedia]:
    """Drive links whose form is valid; any other entry is skipped."""
    if not isinstance(raw, list):
        return []
    links = []
    for item in raw:
        if isinstance(item, dict) and isinstance(item.get("url"), str) and item["url"].strip():
            title = item.get("title") if isinstance(item.get("title"), str) else ""
            links.append(ShowcaseMedia(title=title.strip() or item["url"], url=item["url"].strip()))
    return links


def get_showcase(db: Session, commission_id: str) -> CommissionShowcase:
    """Showcase of one commission, empty if the EB has none or the views are missing."""
    try:
        with db.begin_nested():
            row = db.execute(SHOWCASE_SQL, {"id": commission_id}).first()
            objectives = db.execute(OBJECTIVES_SQL, {"id": commission_id}).all()
    except DBAPIError:
        logger.warning("bureau showcase views unreadable, empty showcase")
        return CommissionShowcase()
    return CommissionShowcase(
        activities=row.activities if row else None,
        media=_media(row.media) if row else [],
        objectives=[
            ShowcaseObjective(id=str(o.id), year=o.year, title=o.title, status=o.status) for o in objectives
        ],
    )
