from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime, date
from app.schemas.user import UserSummary


class ThemeBase(BaseModel):
    """Base theme schema"""
    title: str
    description: str
    category: Optional[str] = None


class CreateThemeRequest(ThemeBase):
    """Schema for creating a theme (member submission)"""
    pass


class ThemeResponse(ThemeBase):
    """Schema for theme response"""
    id: str
    status: str
    submittedBy: Optional[UserSummary] = Field(None, alias="submitted_by")
    submittedAt: Optional[str] = Field(None, alias="submitted_at")
    reviewedAt: Optional[str] = Field(None, alias="reviewed_at")
    reviewedBy: Optional[str] = Field(None, alias="reviewed_by")
    reviewNotes: Optional[str] = Field(None, alias="review_notes")
    sessionCount: int = Field(0, alias="session_count")
    nextSessionDate: Optional[str] = Field(None, alias="next_session_date")
    lastSessionDate: Optional[str] = Field(None, alias="last_session_date")
    likes: int = 0
    createdAt: Optional[str] = Field(None, alias="created_at")
    updatedAt: Optional[str] = Field(None, alias="updated_at")
    
    class Config:
        from_attributes = True
        populate_by_name = True


class ThemeWindowStatusResponse(BaseModel):
    """Schema for theme proposal window status"""
    isOpen: bool = Field(..., alias="is_open")
    startDate: Optional[str] = Field(None, alias="start_date")
    endDate: Optional[str] = Field(None, alias="end_date")
    daysRemaining: Optional[int] = Field(None, alias="days_remaining")
    nextOpeningDate: Optional[str] = Field(None, alias="next_opening_date")
    userProposals: Optional[List[ThemeResponse]] = Field(None, alias="user_proposals")
    
    class Config:
        populate_by_name = True
