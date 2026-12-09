from sqlalchemy import Boolean, Column, Date, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship
from app.database import Base
import uuid
from datetime import datetime


class User(Base):
    __tablename__ = "users"
    
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    password_hash = Column(String(255), nullable=True)  # NULL for OTP-only auth
    role = Column(String(20), nullable=False, default="member", index=True)  # member, admin, super_admin, guest
    status = Column(String(20), nullable=False, default="active", index=True)  # active, suspended
    phone = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)
    postal_code = Column(String(20), nullable=True)
    city = Column(String(100), nullable=True)
    bio = Column(Text, nullable=True)
    avatar_url = Column(String(500), nullable=True)
    member_since = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime, nullable=True)
    # Set when the responsables confirmed a new member's membership (triggers the second welcome mail)
    welcome_confirmed_at = Column(DateTime, nullable=True)
    # Last year the member was wished a happy birthday (keeps the daily job idempotent)
    last_birthday_mail_year = Column(Integer, nullable=True)
    # Secret of the calendar subscription link (see CalendarService): never exported, never logged
    calendar_token = Column(String(64), unique=True, index=True, nullable=True)

    # Extended profile (see app.core.profile for who sees what)
    date_of_birth = Column(Date, nullable=True)
    emergency_contact_name = Column(String(150), nullable=True)
    emergency_contact_phone = Column(String(30), nullable=True)
    job_title = Column(String(150), nullable=True)
    skills = Column(JSONB, nullable=True)  # ["Droit des associations", "Photographie"]
    social_links = Column(JSONB, nullable=True)  # [{"type": "linkedin", "url": "https://..."}]
    field_visibility = Column(JSONB, nullable=True)  # {"phone": "members", ...}
    photo_refused = Column(Boolean, nullable=False, default=False, server_default="false")
    video_refused = Column(Boolean, nullable=False, default=False, server_default="false")
    
    # Relationships
    submitted_themes = relationship("Theme", back_populates="submitted_by_user", foreign_keys="Theme.submitted_by")
    reviewed_themes = relationship("Theme", back_populates="reviewed_by_user", foreign_keys="Theme.reviewed_by")
    created_windows = relationship("ThemeProposalWindow", back_populates="creator")
    session_registrations = relationship("SessionRegistration", back_populates="user", cascade="all, delete-orphan")
    work_group_memberships = relationship("WorkGroupMember", back_populates="user", cascade="all, delete-orphan")
    created_resources = relationship("Resource", back_populates="creator", foreign_keys="Resource.created_by")
    poll_votes = relationship("PollVote", back_populates="user", cascade="all, delete-orphan")
    questionnaire_responses = relationship(
        "QuestionnaireResponse",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    feedbacks = relationship("Feedback", back_populates="submitter")

