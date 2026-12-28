from sqlalchemy import Column, String, Text, Date, DateTime, ForeignKey, CheckConstraint, text
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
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

    # v2 (EM-006): profile and directory. Each key of directory_visibility says
    # whether the matching field is shown in public.directory_members.
    directory_visibility = Column(
        JSONB,
        nullable=False,
        # Everything hidden by default. jsonb_build_object rather than a JSON literal:
        # text() would read the colon before false as a bind parameter.
        server_default=text(
            "jsonb_build_object('phone', false, 'personal_email', false, 'city', false, "
            "'birth_date', false, 'job_title', false, 'links', false, 'cv_url', false)"
        ),
    )
    personal_email = Column(Text, nullable=True)
    birth_date = Column(Date, nullable=True)
    emergency_contact = Column(JSONB, nullable=True)  # never returned to members, Bureau only
    job_title = Column(Text, nullable=True)
    links = Column(JSONB, nullable=True, server_default=text("'[]'::jsonb"))
    cv_url = Column(Text, nullable=True)
    what_i_do = Column(Text, nullable=True)
    skills = Column(ARRAY(Text), nullable=True, server_default=text("'{}'::text[]"))
    needs = Column(Text, nullable=True)
    announcements_seen_at = Column(DateTime(timezone=True), nullable=True)

    # admin and super_admin stay allowed while the v1 runs; the go-live script
    # narrows the role check to ('guest', 'member').
    __table_args__ = (
        CheckConstraint("role IN ('guest','member','admin','super_admin')", name="ck_users_role"),
        CheckConstraint("status IN ('active','suspended')", name="ck_users_status"),
    )
    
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
    feedbacks = relationship("Feedback", back_populates="submitter", foreign_keys="Feedback.submitted_by")

