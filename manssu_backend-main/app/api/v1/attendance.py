from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.permissions import SECRETARIAT, admin_or_commission
from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.common import APIResponse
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
