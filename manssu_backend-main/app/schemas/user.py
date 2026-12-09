from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Literal, Optional, List, Dict
from datetime import date, datetime

from app.core.profile import AUDIENCES, MAX_SKILLS, MAX_SKILL_LENGTH, MAX_SOCIAL_LINKS, SOCIAL_LINK_TYPES, VISIBILITY_FIELDS

SocialLinkType = Literal["linkedin", "website", "twitter", "instagram", "github", "other"]


class SocialLink(BaseModel):
    """A link on the profile card. LinkedIn comes first, a personal website counts as a link too."""
    type: SocialLinkType
    url: str = Field(..., max_length=500)

    @field_validator("url")
    @classmethod
    def only_https(cls, value: str) -> str:
        value = value.strip()
        if not value.lower().startswith("https://") or len(value) < 12 or " " in value:
            raise ValueError("Le lien doit commencer par https://")
        return value


class UserBase(BaseModel):
    """Base user schema"""
    email: EmailStr
    firstName: str = Field(..., alias="first_name")
    lastName: str = Field(..., alias="last_name")
    phone: Optional[str] = None
    address: Optional[str] = None
    postalCode: Optional[str] = Field(None, alias="postal_code")
    city: Optional[str] = None
    bio: Optional[str] = None
    avatar: Optional[str] = Field(None, alias="avatar_url")
    role: str = "member"
    
    class Config:
        populate_by_name = True


class UserCreate(UserBase):
    """Schema for creating a user"""
    pass


class UserUpdate(BaseModel):
    """Schema for updating a user"""
    firstName: Optional[str] = Field(None, alias="first_name")
    lastName: Optional[str] = Field(None, alias="last_name")
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    postalCode: Optional[str] = Field(None, alias="postal_code")
    city: Optional[str] = None
    bio: Optional[str] = None
    avatar: Optional[str] = Field(None, alias="avatar_url")
    role: Optional[str] = None
    status: Optional[str] = None
    # Extended profile
    dateOfBirth: Optional[date] = None
    emergencyContactName: Optional[str] = Field(None, max_length=150)
    emergencyContactPhone: Optional[str] = Field(None, min_length=6, max_length=30)
    jobTitle: Optional[str] = Field(None, max_length=150)
    socialLinks: Optional[List[SocialLink]] = None
    skills: Optional[List[str]] = None
    fieldVisibility: Optional[Dict[str, str]] = None
    photoRefused: Optional[bool] = None
    videoRefused: Optional[bool] = None

    class Config:
        populate_by_name = True

    @field_validator("skills")
    @classmethod
    def clean_skills(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        """Trimmed, blanks dropped, duplicates (ignoring case) dropped, bounded."""
        if value is None:
            return value
        cleaned: List[str] = []
        seen = set()
        for item in value:
            skill = " ".join(item.split())
            if not skill:
                continue
            if len(skill) > MAX_SKILL_LENGTH:
                raise ValueError(f"Une compétence fait {MAX_SKILL_LENGTH} caractères au maximum")
            if skill.lower() not in seen:
                seen.add(skill.lower())
                cleaned.append(skill)
        if len(cleaned) > MAX_SKILLS:
            raise ValueError(f"{MAX_SKILLS} compétences au maximum")
        return cleaned

    @field_validator("dateOfBirth")
    @classmethod
    def plausible_birth_date(cls, value: Optional[date]) -> Optional[date]:
        if value is not None and not (date(1900, 1, 1) <= value < date.today()):
            raise ValueError("Date de naissance invalide")
        return value

    @field_validator("socialLinks")
    @classmethod
    def few_links(cls, value):
        if value is not None and len(value) > MAX_SOCIAL_LINKS:
            raise ValueError(f"{MAX_SOCIAL_LINKS} liens au maximum")
        return value

    @field_validator("fieldVisibility")
    @classmethod
    def known_visibility(cls, value):
        if value is None:
            return value
        for field, audience in value.items():
            if field not in VISIBILITY_FIELDS:
                raise ValueError(f"Champ inconnu : {field}")
            if audience not in AUDIENCES:
                raise ValueError(f"Visibilité inconnue : {audience}")
        return value


class UserResponse(UserBase):
    """Schema for user response"""
    id: str
    status: str
    name: Optional[str] = None  # Computed: firstName + lastName
    sessionsCount: Optional[int] = 0
    feedbacksCount: Optional[int] = 0
    themesCount: Optional[int] = 0
    memberSince: Optional[str] = Field(None, alias="member_since")
    createdAt: Optional[str] = Field(None, alias="created_at")
    updatedAt: Optional[str] = Field(None, alias="updated_at")
    lastLogin: Optional[str] = Field(None, alias="last_login")
    pollHistory: Optional[List[Dict]] = None  # List of polls user voted on with choices
    feedbacksHistory: Optional[List[Dict]] = None  # List of feedbacks submitted by user
    sessionAttendanceHistory: Optional[List[Dict]] = None  # List of sessions user registered for/attended
    # Extended profile: filled for the person themselves and for admins, never in the members list
    dateOfBirth: Optional[str] = None
    emergencyContactName: Optional[str] = None
    emergencyContactPhone: Optional[str] = None
    jobTitle: Optional[str] = None
    socialLinks: Optional[List[Dict]] = None
    skills: Optional[List[str]] = None
    fieldVisibility: Optional[Dict[str, str]] = None
    photoRefused: Optional[bool] = None
    videoRefused: Optional[bool] = None
    profileComplete: Optional[bool] = None
    missingFields: Optional[List[str]] = None
    
    class Config:
        from_attributes = True
        populate_by_name = True


class UserSummary(BaseModel):
    """Simplified user schema for nested responses"""
    id: str
    name: str
    avatar: Optional[str] = None
    
    class Config:
        from_attributes = True

