"""Scheduled jobs of the application. Importing this module registers them with the scheduler
(see app.services.scheduler); app.main imports it at startup.

Each job must be idempotent: the Vercel cron may run late or be triggered by hand."""
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.services.absence_alert_service import AbsenceAlertService
from app.services.guest_limit_service import GuestLimitAlertService
from app.services.birthday_service import BirthdayService
from app.services.feedback_reminder_service import FeedbackReminderService
from app.services.invite_service import InviteService
from app.services.media_consent_service import MediaConsentDigestService
from app.services.notification_service import NotificationService
from app.services.scheduler import cron_job
from app.services.session_reminder_service import SessionReminderService


@cron_job("absence_alerts")
def absence_alerts(db: Session, now: datetime) -> Optional[dict]:
    return AbsenceAlertService(db).run(now)


@cron_job("expire_invites")
def expire_invites(db: Session, now: datetime) -> Optional[dict]:
    return {"expired": InviteService(db).expire_stale_invites(now)}


@cron_job("guest_limit_alerts")
def guest_limit_alerts(db: Session, now: datetime) -> Optional[dict]:
    return GuestLimitAlertService(db).run()


@cron_job("media_consent_digest")
def media_consent_digest(db: Session, now: datetime) -> Optional[dict]:
    return MediaConsentDigestService(db).run(now)


@cron_job("birthday_mails")
def birthday_mails(db: Session, now: datetime) -> Optional[dict]:
    return BirthdayService(db).run(now)


@cron_job("purge_notifications")
def purge_notifications(db: Session, now: datetime) -> Optional[dict]:
    return {"purged": NotificationService(db).purge_old(now)}


@cron_job("session_reminders")
def session_reminders(db: Session, now: datetime) -> Optional[dict]:
    return SessionReminderService(db).run(now)


@cron_job("feedback_reminders")
def feedback_reminders(db: Session, now: datetime) -> Optional[dict]:
    return FeedbackReminderService(db).run(now)
