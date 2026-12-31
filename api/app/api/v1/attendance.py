"""Attendance by QR (EM-017). The EB opens the window and shows the QR (EB-028); the member
scans it with their phone. Guests registered to the session scan too (not members_only)."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas.attendance import ScanCheckRequest, ScanCheckResponse, ScanRequest, ScanResponse
from app.schemas.common import APIResponse
from app.services.attendance_scan import AttendanceScanService, ScanRefused

router = APIRouter()


@router.post("/check", response_model=APIResponse)
async def check_scan(data: ScanCheckRequest, db: Session = Depends(get_db)):
    """Check a scanned code before the login (no account needed): returns a token valid for
    10 minutes that stands for the code, since the code changes every 15 seconds."""
    try:
        token = AttendanceScanService(db).check(data.windowId, data.code)
    except ScanRefused as refused:
        raise HTTPException(status_code=refused.status_code, detail=refused.message)
    return APIResponse(success=True, data=ScanCheckResponse(scanToken=token).model_dump())


@router.post("/scan", response_model=APIResponse)
async def scan(data: ScanRequest, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    """Record one's attendance (session_attendances, method qr). 410: QR no longer valid;
    403: not registered, with the message set in the EB."""
    if not data.scanToken and not (data.windowId and data.code):
        raise HTTPException(status_code=400, detail="QR code incomplet. Scannez-le de nouveau.")
    try:
        result = AttendanceScanService(db).scan(
            str(current_user.id), window_id=data.windowId, code=data.code, token=data.scanToken
        )
    except ScanRefused as refused:
        raise HTTPException(status_code=refused.status_code, detail=refused.message)
    message = "Présence déjà enregistrée" if result.already_recorded else "Présence enregistrée"
    return APIResponse(
        success=True,
        message=message,
        data=ScanResponse(
            sessionId=result.session_id, sessionTitle=result.session_title, alreadyRecorded=result.already_recorded
        ).model_dump(),
    )
