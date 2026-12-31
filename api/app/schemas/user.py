from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool, field_validator
from typing import Optional, List, Dict
from datetime import datetime


class UserBase(BaseModel):
    """Base user schema.

    email is a plain str here: UserResponse inherits it, and an address already stored
    (a reserved domain such as @example.test, or a masked "t***@..." in dev) must never
    make a response fail. The address is validated on input only (UserCreate, UserUpdate,
    login, invitation).
    """
    email: str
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
    email: EmailStr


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
    # No status: the Espace Bureau suspends and reactivates a member (EB-022, EM-026).

    class Config:
        populate_by_name = True


class MyProfileUpdate(BaseModel):
    """What a member changes on their own profile (PATCH /users/me, EM-013).

    Only the fields of the profile screen, written to public.users as the EB reads them:
    trimmed, an empty optional field stored as NULL, lengths of the columns. Unknown keys
    (email, role, status, or « country » that the screen still sends) are ignored.
    Only the keys sent are changed.
    """
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    firstName: Optional[str] = Field(None, alias="first_name", max_length=100)
    lastName: Optional[str] = Field(None, alias="last_name", max_length=100)
    phone: Optional[str] = Field(None, max_length=20)
    address: Optional[str] = Field(None, max_length=500)
    postalCode: Optional[str] = Field(None, alias="postal_code", max_length=20)
    city: Optional[str] = Field(None, max_length=100)
    bio: Optional[str] = Field(None, max_length=2000)
    avatar: Optional[str] = Field(None, alias="avatar_url", max_length=500)

    @field_validator("*", mode="before")
    @classmethod
    def _trim(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("firstName", "lastName")
    @classmethod
    def _name_required(cls, value):
        if value is None:
            raise ValueError("Le prénom et le nom ne peuvent pas être vides")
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
    # v2 profile fields (EM-006, EM-031). Only in the full schema: the member's own /me
    # and the v1 admin routes (EM-009). Other members get MemberPublicProfile.
    personalEmail: Optional[str] = None
    birthDate: Optional[str] = None
    emergencyContact: Optional[Dict] = None
    jobTitle: Optional[str] = None
    links: Optional[List] = None
    cvUrl: Optional[str] = None
    directoryVisibility: Optional[Dict[str, bool]] = None
    pollHistory: Optional[List[Dict]] = None  # List of polls user voted on with choices
    feedbacksHistory: Optional[List[Dict]] = None  # List of feedbacks submitted by user
    sessionAttendanceHistory: Optional[List[Dict]] = None  # List of sessions user registered for/attended
    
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



# ============ Public profile of a member (EM-009) ============

# Keys of users.directory_visibility: each one shows the matching field to the other
# members when it is true. Hidden by default (docs/schema-workspace/dictionnaire.csv).
DIRECTORY_VISIBILITY_KEYS = ("phone", "personal_email", "city", "birth_date", "job_title", "links", "cv_url")


class DirectoryVisibilityUpdate(BaseModel):
    """What a member shows in the directory, field by field (EM-014).

    Two levels per field: visible (true) or hidden (false). Only the keys of
    users.directory_visibility; any other key is refused (422), so there is no way to
    leave the directory, nor to show the address, postal code or emergency contact.
    Keys not sent keep their value.
    """
    model_config = ConfigDict(extra="forbid")

    phone: Optional[StrictBool] = None
    personal_email: Optional[StrictBool] = None
    city: Optional[StrictBool] = None
    birth_date: Optional[StrictBool] = None
    job_title: Optional[StrictBool] = None
    links: Optional[StrictBool] = None
    cv_url: Optional[StrictBool] = None


class MemberCommission(BaseModel):
    id: str
    name: str


class MemberPublicProfile(BaseModel):
    """What a member may see of another member (EM-009). The only schema for that.

    - Always: name, photo, bio, date of arrival, commissions (and the v1 role badge).
    - Only if the owner made it visible (users.directory_visibility, hidden by default):
      phone, personalEmail, city, birthDate, jobTitle, links, cvUrl. Otherwise null.
    - Never: login e-mail, address, postal code, emergency contact, status, last login.
    Built by app/services/member_directory.py only.
    """
    id: str
    firstName: str
    lastName: str
    name: str
    avatar: Optional[str] = None
    bio: Optional[str] = None
    memberSince: Optional[str] = None
    role: str
    commissions: List[MemberCommission] = []
    phone: Optional[str] = None
    personalEmail: Optional[str] = None
    city: Optional[str] = None
    birthDate: Optional[str] = None
    jobTitle: Optional[str] = None
    links: Optional[List] = None
    cvUrl: Optional[str] = None
