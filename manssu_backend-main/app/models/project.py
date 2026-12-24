"""Projects and taskforces (v2, EM-006)."""
from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID

from app.database import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Text, nullable=False, server_default=text("'proposed'"))
    lead_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    commission_id = Column(UUID(as_uuid=True), ForeignKey("commissions.id"), nullable=True)
    drive_url = Column(Text, nullable=True)
    closing_report = Column(Text, nullable=True)  # required to move to closed
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))  # trigger
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('proposed','approved','preparing','in_progress','paused','closed','archived')",
            name="ck_projects_status",
        ),
        CheckConstraint(
            "status <> 'closed' OR nullif(btrim(closing_report), '') IS NOT NULL",
            name="ck_projects_closing_report",
        ),
    )


class ProjectMilestone(Base):
    __tablename__ = "project_milestones"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    project_id = Column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title = Column(Text, nullable=False)
    due_on = Column(Date, nullable=False)
    done_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))  # trigger


class Taskforce(Base):
    __tablename__ = "taskforces"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    project_id = Column(UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Text, nullable=False, server_default=text("'recruiting'"))  # recruiting, active, closed
    lead_user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))  # trigger
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)

    __table_args__ = (
        CheckConstraint("status IN ('recruiting','active','closed')", name="ck_taskforces_status"),
    )


class TaskforceMember(Base):
    __tablename__ = "taskforce_members"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    taskforce_id = Column(UUID(as_uuid=True), ForeignKey("taskforces.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    joined_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    left_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "uq_taskforce_members_active", "taskforce_id", "user_id",
            unique=True, postgresql_where=text("left_at IS NULL"),
        ),
    )


class TaskforceTask(Base):
    __tablename__ = "taskforce_tasks"

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    taskforce_id = Column(UUID(as_uuid=True), ForeignKey("taskforces.id"), nullable=False, index=True)
    title = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    assignee_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]"))
    priority = Column(Text, nullable=False, server_default=text("'normal'"))  # low, normal, high
    postponed_count = Column(Integer, nullable=False, server_default=text("0"))
    status = Column(Text, nullable=False, server_default=text("'todo'"))
    starts_on = Column(Date, nullable=True)
    due_on = Column(Date, nullable=True)
    estimate_hours = Column(Numeric(6, 1), nullable=True)
    validated_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    validated_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=text("now()"))  # trigger
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)

    __table_args__ = (
        CheckConstraint("priority IN ('low','normal','high')", name="ck_taskforce_tasks_priority"),
        CheckConstraint("postponed_count >= 0", name="ck_taskforce_tasks_postponed"),
        CheckConstraint(
            "status IN ('todo','in_progress','in_validation','done')", name="ck_taskforce_tasks_status"
        ),
        CheckConstraint("due_on >= starts_on", name="ck_taskforce_tasks_dates"),
        CheckConstraint("estimate_hours >= 0", name="ck_taskforce_tasks_estimate"),
    )
