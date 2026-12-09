"""EM-069: a member can export their data and delete their account, which anonymizes it."""
import json
import uuid
from datetime import date, datetime, time, timedelta

import pytest

from app.models.attendance import Attendance
from app.models.audit_log import AuditLog
from app.models.feedback import Feedback
from app.models.invitation_request import InvitationRequest
from app.models.otp import OTP
from app.models.session import Session as SessionModel, SessionRegistration
from app.models.session_invite import SessionInvite
from app.models.user import User
from app.services import privacy_service as module
from app.services.audit_service import AuditAction, AuditService
from app.services.privacy_service import (
    ANONYMIZED_LABEL,
    EXPORT_SOURCES,
    unclassified_user_foreign_keys,
)
from tests.conftest import auth_headers, make_user

EXPORT = "/api/v1/users/me/export"
DELETE = "/api/v1/users/me/delete"


def make_session(db, title="Séance"):
    session = SessionModel(
        id=uuid.uuid4(), title=title, type="workshop", date=date.today() - timedelta(days=3), start_time=time(19, 0),
        end_time=time(21, 0), max_participants=30, registered=0, status="completed",
    )
    db.add(session)
    db.commit()
    return session


def rich_member(db):
    """A member with a full profile and some history."""
    member = make_user(db)
    member.first_name, member.last_name = "Camille", "Durand"
    member.address, member.city, member.postal_code, member.bio = "12 rue des Lilas", "Paris", "75011", "Ma bio"
    member.job_title = "Architecte"
    member.social_links = [{"type": "linkedin", "url": "https://linkedin.com/in/camille"}]
    member.field_visibility = {"phone": "members"}
    member.avatar_url = "https://cdn.example.com/avatars/x/me.png"
    db.commit()
    session = make_session(db)
    db.add(SessionRegistration(session_id=session.id, user_id=member.id, attended=True))
    db.add(Attendance(session_id=session.id, user_id=member.id, present=True, method="qr"))
    db.commit()
    return member, session


# --- the export -----------------------------------------------------------------------------------------------


def test_the_export_contains_the_profile_and_the_history(client, db):
    member, session = rich_member(db)

    response = client.get(EXPORT, headers=auth_headers(member))

    assert response.status_code == 200
    body = json.loads(response.content)
    assert body["user"]["email"] == member.email
    assert body["user"]["phone"] == member.phone
    assert body["user"]["emergency_contact_name"] == "Contact Test"
    assert body["user"]["social_links"][0]["type"] == "linkedin"
    assert [r["session_id"] for r in body["data"]["session_registrations"]] == [str(session.id)]
    assert [r["present"] for r in body["data"]["attendances"]] == [True]
    assert body["exportedAt"]


def test_the_export_is_a_download_and_never_carries_secrets(client, db):
    member, _ = rich_member(db)
    member.password_hash = "$2b$12$secret-hash"
    db.commit()

    response = client.get(EXPORT, headers=auth_headers(member))

    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["content-type"].startswith("application/json")
    assert "password_hash" not in response.text and "secret-hash" not in response.text


def test_the_export_only_holds_the_callers_own_data(client, db):
    member, session = rich_member(db)
    other = make_user(db)
    other.address = "Adresse de l'autre"
    db.add(SessionRegistration(session_id=session.id, user_id=other.id, attended=True))
    db.add(Feedback(id=uuid.uuid4(), subject="Retour", category="general", type="suggestion", message="m", submitted_by=other.id))
    db.commit()

    text = client.get(EXPORT, headers=auth_headers(member)).text

    assert "Adresse de l'autre" not in text and other.email not in text and str(other.id) not in text
    assert len(json.loads(text)["data"]["session_registrations"]) == 1
    assert json.loads(text)["data"]["feedbacks"] == []


def test_a_row_tied_to_two_people_does_not_reveal_the_other(client, db):
    member, session = rich_member(db)
    admin = make_user(db, role="admin")
    db.query(Attendance).update({"recorded_by": admin.id})
    db.commit()

    text = client.get(EXPORT, headers=auth_headers(member)).text

    assert str(admin.id) not in text


def test_the_export_includes_what_the_member_wrote(client, db):
    member, _ = rich_member(db)
    db.add(Feedback(id=uuid.uuid4(), subject="Mon retour", category="general", type="suggestion", message="Très bien", submitted_by=member.id))
    db.commit()

    data = json.loads(client.get(EXPORT, headers=auth_headers(member)).text)["data"]

    assert [f["subject"] for f in data["feedbacks"]] == ["Mon retour"]


def test_the_export_requires_login(client):
    assert client.get(EXPORT).status_code in (401, 403)


def test_the_export_stays_available_while_the_account_is_blocked(client, db):
    member = make_user(db, complete=False)

    assert client.get(EXPORT, headers=auth_headers(member)).status_code == 200


def test_every_user_foreign_key_is_classified():
    """A new table pointing at users must say whether it is data about the person (exported and
    kept on deletion) or an actor column, in app/services/privacy_service.py."""
    assert unclassified_user_foreign_keys() == []


def test_the_export_sources_name_real_tables_and_columns():
    from app.database import Base

    for table, columns in EXPORT_SOURCES.items():
        assert table in Base.metadata.tables, table
        for column in columns:
            assert column in Base.metadata.tables[table].c, f"{table}.{column}"


# --- deleting the account ----------------------------------------------------------------------------------------


def delete(client, user, email=None):
    return client.post(DELETE, json={"email": email if email is not None else user.email}, headers=auth_headers(user))


def test_deleting_erases_everything_that_identifies_the_person(client, db):
    member, _ = rich_member(db)
    original_email = member.email

    response = delete(client, member)

    assert response.status_code == 200
    db.refresh(member)
    assert member.email != original_email and member.email.endswith("@anonymized.example.com")
    assert (member.first_name, member.last_name) == ("Ancien", "membre")
    for attribute in (
        "phone", "address", "postal_code", "city", "bio", "avatar_url", "date_of_birth", "emergency_contact_name",
        "emergency_contact_phone", "job_title", "social_links", "field_visibility", "password_hash",
    ):
        assert getattr(member, attribute) is None, attribute
    assert member.status == "deleted"
    assert original_email not in "".join(str(v) for v in member.__dict__.values())


def test_the_participation_history_is_kept(client, db):
    member, session = rich_member(db)

    delete(client, member)

    assert db.query(SessionRegistration).filter_by(user_id=member.id).count() == 1
    assert db.query(Attendance).filter_by(user_id=member.id).count() == 1
    assert db.query(User).filter_by(id=member.id).count() == 1


def test_the_account_is_locked_right_away(client, db):
    member, _ = rich_member(db)
    headers = auth_headers(member)

    delete(client, member)

    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/send-otp", json={"email": "deleted@anonymized.example.com"}).status_code == 400


def test_copies_of_the_identity_elsewhere_are_erased(client, db):
    member, session = rich_member(db)
    db.add(OTP(email=member.email, code="x" * 64, expires_at=datetime.utcnow() + timedelta(minutes=5)))
    db.add(SessionInvite(code="abc123", email=member.email, session_id=session.id, expires_at=datetime.utcnow(), status="used"))
    sponsor = make_user(db)
    db.add(InvitationRequest(id=uuid.uuid4(), email=member.email, full_name="Camille Durand", reason="r", session_id=session.id, requested_by=sponsor.id))
    db.commit()
    email = member.email

    delete(client, member)

    assert db.query(OTP).filter_by(email=email).count() == 0
    assert db.query(SessionInvite).filter_by(email=email).count() == 0
    request = db.query(InvitationRequest).one()
    assert request.email != email and request.full_name == "Ancien membre"


def test_the_audit_trail_keeps_its_entries_but_loses_the_identity(client, db):
    member, _ = rich_member(db)
    admin = make_user(db, role="admin")
    audit = AuditService(db)
    audit.record(admin, AuditAction.USER_SUSPENDED, "user", str(member.id), target_label=member.email)
    audit.record(member, AuditAction.ATTENDANCE_SCAN_OPENED, "session", "s1", target_label="Séance")
    db.commit()
    email = member.email

    delete(client, member)

    labels = " ".join(f"{e.actor_label} {e.target_label}" for e in db.query(AuditLog).all())
    assert email not in labels
    assert db.query(AuditLog).filter_by(action="user.suspended").one().target_label == ANONYMIZED_LABEL
    assert db.query(AuditLog).filter_by(action="user.anonymized").count() == 1


def test_the_stored_photo_is_removed(client, db, monkeypatch):
    deleted = []

    class FakeStorage:
        public_base_url = "https://cdn.example.com"

        def delete_file(self, reference):
            deleted.append(reference)

    monkeypatch.setattr(module, "R2StorageService", FakeStorage)
    member, _ = rich_member(db)

    delete(client, member)

    assert deleted == ["avatars/x/me.png"]


def test_a_confirmation_mail_goes_to_the_old_address(client, db, sent_emails):
    member, _ = rich_member(db)
    email = member.email

    delete(client, member)

    (mail,) = [m for m in sent_emails if m["to_email"] == email]
    assert "supprimé" in mail["subject"]


def test_a_failing_mail_or_storage_does_not_undo_the_deletion(client, db, monkeypatch):
    class Broken:
        public_base_url = "https://cdn.example.com"

        def delete_file(self, reference):
            raise RuntimeError("bucket unreachable")

    monkeypatch.setattr(module, "R2StorageService", Broken)
    monkeypatch.setattr(module.ResendEmailService, "send_notification_email", lambda self, **kw: 1 / 0)
    member, _ = rich_member(db)

    response = delete(client, member)

    assert response.status_code == 200
    db.refresh(member)
    assert member.status == "deleted"


def test_the_member_must_type_their_own_email_to_confirm(client, db):
    member, _ = rich_member(db)

    wrong = delete(client, member, email="someone.else@example.com")
    missing = client.post(DELETE, json={}, headers=auth_headers(member))

    assert wrong.status_code == 422 and missing.status_code == 422
    db.refresh(member)
    assert member.status == "active"


def test_the_confirmation_ignores_case_and_spaces(client, db):
    member, _ = rich_member(db)

    assert delete(client, member, email=f"  {member.email.upper()} ").status_code == 200


def test_the_only_super_admin_cannot_delete_their_account(client, db):
    root = make_user(db, role="super_admin")

    response = delete(client, root)

    assert response.status_code == 409
    db.refresh(root)
    assert root.status == "active"


def test_a_super_admin_can_delete_theirs_when_another_remains(client, db):
    root, other = make_user(db, role="super_admin"), make_user(db, role="super_admin")

    assert delete(client, root).status_code == 200


def test_deleted_accounts_are_gone_from_the_lists(client, db):
    member, _ = rich_member(db)
    admin = make_user(db, role="admin")
    delete(client, member)

    directory = client.get("/api/v1/directory?limit=100", headers=auth_headers(admin)).json()["data"]["data"]
    members = client.get("/api/v1/members?limit=100", headers=auth_headers(admin)).json()["data"]
    users = client.get("/api/v1/users?limit=100", headers=auth_headers(admin)).json()["data"]["data"]

    assert str(member.id) not in {r["id"] for r in directory}
    assert str(member.id) not in {r["id"] for r in members["data"]}
    assert "Ancien" not in str(directory)
    assert str(member.id) not in {r["id"] for r in users}


def test_deleting_is_possible_while_the_account_is_blocked(client, db):
    member = make_user(db, complete=False)

    assert delete(client, member).status_code == 200


def test_the_deletion_is_traced_without_the_identity(client, db):
    member, _ = rich_member(db)

    delete(client, member)

    entry = db.query(AuditLog).filter_by(action="user.anonymized").one()
    assert entry.target_id == str(member.id) and entry.target_label == ANONYMIZED_LABEL
