"""Work groups of a session (EM-071), mounted under /api/v1/sessions.

Seen by the registrants of the session (guests included while their access is open) and by
the members of a commission that holds manage_session_plan, who draw and rework them.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from app.schemas.session import WorkGroupDrawRequest, WorkGroupPlaceRequest
from app.services.work_group_service import WorkGroupRefused, WorkGroupService

router = APIRouter()


def _run(action):
    try:
        return action()
    except WorkGroupRefused as refused:
        raise HTTPException(status_code=refused.status_code, detail=refused.message)


@router.get("/{session_id}/groups", response_model=APIResponse)
async def get_session_groups(
    session_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Groups of the session: registrants and the commission of the plan only (EM-071)."""
    groups = _run(lambda: WorkGroupService(db).visible_groups(session_id, current_user))
    return APIResponse(success=True, data=groups)


@router.get("/{session_id}/groups/permissions", response_model=APIResponse)
async def get_work_group_permissions(
    session_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """{canManageGroups}: shows the screen of the commission (manage_session_plan)."""
    return APIResponse(success=True, data={"canManageGroups": WorkGroupService(db).can_manage(current_user)})


@router.get("/{session_id}/groups/manage", response_model=APIResponse)
async def get_work_groups_to_manage(
    session_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Groups and every registrant with their group, for the commission (403 otherwise)."""
    data = _run(lambda: WorkGroupService(db).manage_view(session_id, current_user))
    return APIResponse(success=True, data=data)


@router.post("/{session_id}/groups", response_model=APIResponse)
async def draw_work_groups(
    session_id: str, body: WorkGroupDrawRequest,
    db: Session = Depends(get_db), current_user=Depends(get_current_user),
):
    """Draws the groups at random among the registrants and replaces the previous ones."""
    groups = _run(lambda: WorkGroupService(db).draw(
        session_id, current_user, body.numberOfGroups, body.withLeaders
    ))
    return APIResponse(success=True, message="Groupes tirés", data=groups)


@router.patch("/{session_id}/groups/members/{user_id}", response_model=APIResponse)
async def place_in_work_group(
    session_id: str, user_id: str, body: WorkGroupPlaceRequest,
    db: Session = Depends(get_db), current_user=Depends(get_current_user),
):
    """Moves a registrant (groupId), takes them out (groupId null) or, without groupId, only
    sets whether they lead their group (isLeader)."""
    move = "groupId" in body.model_fields_set
    groups = _run(lambda: WorkGroupService(db).place(
        session_id, current_user, user_id, body.groupId, body.isLeader, move=move
    ))
    return APIResponse(success=True, message="Groupes mis à jour", data=groups)


@router.delete("/{session_id}/groups", response_model=APIResponse)
async def clear_work_groups(
    session_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)
):
    """Deletes every group of the session."""
    _run(lambda: WorkGroupService(db).clear(session_id, current_user))
    return APIResponse(success=True, message="Groupes supprimés")
