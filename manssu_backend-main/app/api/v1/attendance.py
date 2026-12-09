from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.permissions import SECRETARIAT, admin_or_commission
from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
from typing import Optional

from app.services.absence_alert_service import AbsenceAlertService
from app.services.attendance_service import AttendanceService

router = APIRouter()

# The Secretary (Secretariat commission) and the admins run the attendance
attendance_manager = admin_or_commission(SECRETARIAT)


class ScanRequest(BaseModel):
    code: str = Field(..., min_length=8, max_length=128)


@router.post("/sessions/{session_id}/scan-session", response_model=APIResponse)
async def open_scan_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(attendance_manager),
):
    """Open the QR scan window of a séance (Secretary or admin). Returns the code and the link to
    encode in the QR. Already open: the same code is returned. It closes by itself after one hour."""
    service = AttendanceService(db)
    try:
        scan_session = service.open_scan_session(session_id, current_user)
    except AttendanceService.SessionNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Séance introuvable")
    return APIResponse(success=True, data=service.to_dict(scan_session))


@router.get("/sessions/{session_id}/scan-session", response_model=APIResponse)
async def get_scan_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(attendance_manager),
):
    """The open scan window of a séance, or null when there is none (never opened, closed, expired)."""
    service = AttendanceService(db)
    active = service.get_active(session_id)
    return APIResponse(success=True, data=service.to_dict(active) if active else None)


@router.post("/sessions/{session_id}/scan-session/close", response_model=APIResponse)
async def close_scan_session(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(attendance_manager),
):
    """Close the scan window by hand, before its automatic closing."""
    closed = AttendanceService(db).close_scan_session(session_id, current_user)
    return APIResponse(
        success=True,
        data={"closed": closed},
        message="Session de présence fermée" if closed else "Aucune session de présence ouverte",
    )


@router.post("/scan", response_model=APIResponse)
async def scan(
    data: ScanRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """Record the presence of the logged in person from a scanned code. Members and guests invited
    to the séance can scan; scanning twice is harmless."""
    try:
        result = AttendanceService(db).scan(data.code, current_user)
    except AttendanceService.ScanNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="QR code invalide")
    except AttendanceService.ScanClosed:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="La session de présence est terminée")
    except AttendanceService.NotInvited:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Vous n'êtes pas invité à cette séance")
    return APIResponse(
        success=True,
        data={"sessionTitle": result.session_title, "alreadyRecorded": result.already_recorded},
        message="Présence déjà enregistrée" if result.already_recorded else "Présence enregistrée",
    )


class SetPresenceRequest(BaseModel):
    userIds: List[UUID] = Field(..., min_length=1, max_length=200, description="People to mark, up to 200")
    present: bool = Field(..., description="True to mark present, False to mark absent")


@router.post("/sessions/{session_id}/records", response_model=APIResponse)
async def set_presence(
    session_id: str,
    data: SetPresenceRequest,
    db: Session = Depends(get_db),
    current_user=Depends(attendance_manager),
):
    """Quick multi member validation: mark several people present or absent at once, or correct
    a presence afterwards (admins, Secretary). Only real changes are written and traced; people
    that cannot be marked (unknown, or guests not invited to the séance) are reported in `skipped`."""
    try:
        result = AttendanceService(db).set_presence_bulk(session_id, data.userIds, data.present, current_user)
    except AttendanceService.SessionNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Séance introuvable")
    return APIResponse(
        success=True,
        data={"updated": result.updated, "skipped": result.skipped},
        message="Présences mises à jour",
    )


@router.get("/sessions/{session_id}/records", response_model=APIResponse)
async def list_presence_records(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(attendance_manager),
):
    """The dated presence history of a séance: who, present or not, how (qr or manual) and when."""
    try:
        records = AttendanceService(db).list_records(session_id)
    except AttendanceService.SessionNotFound:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Séance introuvable")
    return APIResponse(success=True, data=records)


@router.get("/absence-alerts", response_model=APIResponse)
async def list_absence_alerts(
    includeFollowedUp: bool = Query(False, description="Also list the alerts already followed up"),
    db: Session = Depends(get_db),
    current_user=Depends(attendance_manager),
):
    """Members who missed 3 séances in a row (raised daily by the scheduled job), biggest streak
    first. By default only those nobody has followed up yet."""
    return APIResponse(success=True, data=AbsenceAlertService(db).list_alerts(includeFollowedUp))


class FollowUpRequest(BaseModel):
    followedUp: bool = Field(..., description="True once somebody got back in touch with the person")
    note: Optional[str] = Field(None, max_length=1000, description="What was said or decided")


@router.patch("/absence-alerts/{alert_id}", response_model=APIResponse)
async def follow_up_absence_alert(
    alert_id: UUID,
    data: FollowUpRequest,
    db: Session = Depends(get_db),
    current_user=Depends(attendance_manager),
):
    """Record that an admin contacted the person (or undo it). Who and when are kept, and traced."""
    alert = AbsenceAlertService(db).follow_up(str(alert_id), data.followedUp, data.note, current_user)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alerte introuvable")
    return APIResponse(success=True, data=alert, message="Suivi mis à jour")
