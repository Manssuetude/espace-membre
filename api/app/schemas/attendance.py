from typing import Optional

from pydantic import BaseModel, Field


class ScanCheckRequest(BaseModel):
    """What the QR carries: /presence?f=<window id>&c=<code> (EM-017)."""
    windowId: str = Field(..., max_length=64)
    code: str = Field(..., max_length=64)


class ScanRequest(BaseModel):
    """Either the scanned code, or the token check-scan gave before the login."""
    windowId: Optional[str] = Field(None, max_length=64)
    code: Optional[str] = Field(None, max_length=64)
    scanToken: Optional[str] = Field(None, max_length=2000)


class ScanCheckResponse(BaseModel):
    scanToken: str


class ScanResponse(BaseModel):
    sessionId: str
    sessionTitle: str
    alreadyRecorded: bool
