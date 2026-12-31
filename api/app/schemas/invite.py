from pydantic import BaseModel, EmailStr, Field
from typing import Optional


class ValidateInviteResponse(BaseModel):
    """Schema for invite validation response"""
    valid: bool
    email: Optional[str] = None
    sessionId: Optional[str] = None
    sessionTitle: Optional[str] = None
    expiresAt: Optional[str] = None
    message: Optional[str] = None


class GuestRegisterRequest(BaseModel):
    """Schema for guest registration"""
    code: str
    firstName: str = Field(..., alias="first_name")
    lastName: str = Field(..., alias="last_name")
    otp: str
    
    class Config:
        populate_by_name = True


class CreateInvitationRequestRequest(BaseModel):
    """Schema for creating an invitation request (by member)"""
    email: EmailStr
    fullName: str = Field(..., alias="full_name", min_length=1, max_length=200)
    reason: str = Field(..., min_length=1)  # Why does the member want to invite this person
    sessionId: str = Field(..., alias="session_id")
    
    class Config:
        populate_by_name = True


class InvitationRequestResponse(BaseModel):
    """Schema for invitation request response"""
    id: str
    email: str
    fullName: str = Field(..., alias="full_name")
    reason: str
    sessionId: str = Field(..., alias="session_id")
    sessionTitle: Optional[str] = None
    requestedBy: str = Field(..., alias="requested_by")
    requestedByName: Optional[str] = None
    status: str  # pending, approved, rejected
    # Never who answered (EB-112): the EM shows a member only the answer and its date.
    reviewedAt: Optional[str] = Field(None, alias="reviewed_at")
    createdAt: str = Field(..., alias="created_at")
    updatedAt: str = Field(..., alias="updated_at")
    
    class Config:
        from_attributes = True
        populate_by_name = True


class MyInvitationRequestResponse(BaseModel):
    """A request of the connected member (EM-074): the answer of the Bureau and, for a refusal,
    its reason (bureau.v_refus_invitations), never who answered."""
    id: str
    email: str
    fullName: str
    sessionId: str
    sessionTitle: Optional[str] = None
    status: str  # pending, approved, rejected
    reviewedAt: Optional[str] = None
    refusalReason: Optional[str] = None
    createdAt: str
