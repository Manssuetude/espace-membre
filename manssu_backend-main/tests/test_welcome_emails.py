"""EM-045 / EM-048: the welcome flow. Validation sends welcome mail 1 to the person and tells the
responsables; confirming the membership sends welcome mail 2. Both come from editable templates."""
import uuid
from datetime import date, time

import pytest

from app.models.audit_log import AuditLog
from app.models.commission import Commission, CommissionMember
from app.models.session import Session as SessionModel, SessionRegistration
from tests.conftest import auth_headers, make_user

GUESTS = "/api/v1/integration/guests"


def person_in(db, commission_name, leader=False, user=None):
    user = user or make_user(db)
    commission = db.query(Commission).filter_by(name=commission_name).first()
    if commission is None:
        commission = Commission(id=uuid.uuid4(), name=commission_name, status="active")
        db.add(commission)
        db.commit()
    if leader:
        commission.leader_id = user.id
    else:
        db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
    return user


def make_guest(db, first="Camille", last="Dupont"):
    session = SessionModel(
        id=uuid.uuid4(), title="Séance", type="workshop", date=date.today(), start_time=time(19, 0),
        end_time=time(21, 0), max_participants=30, registered=0, status="completed",
    )
    db.add(session)
    db.commit()
    guest = make_user(db, role="guest")
    guest.first_name, guest.last_name = first, last
    db.add(SessionRegistration(session_id=session.id, user_id=guest.id, attended=True))
    db.commit()
    return guest


@pytest.fixture
def integration(db):
    return person_in(db, "Intégration")


def validate(client, actor, guest):
    return client.post(f"{GUESTS}/{guest.id}/validate", headers=auth_headers(actor))


def mails_to(sent_emails, user):
    return [m for m in sent_emails if m["to_email"] == user.email]


# --- mail 1 to the person ----------------------------------------------------------------------------------


def test_validation_sends_the_first_welcome_mail_to_the_new_member(client, db, integration, sent_emails):
    guest = make_guest(db)

    validate(client, integration, guest)

    (mail,) = mails_to(sent_emails, guest)
    assert mail["subject"] == "Bienvenue chez Manssuétude, Camille"
    assert "Bonjour Camille" in mail["html_content"]
    assert "{{" not in mail["html_content"] and "{{" not in mail["subject"]
    assert "welcome_member" in mail["tags"]


def test_the_mail_uses_the_text_admins_saved(client, db, integration, sent_emails):
    admin = make_user(db, role="admin")
    client.put(
        "/api/v1/email-templates/welcome_member",
        json={"subject": "Hello {{first_name}} {{last_name}}", "body": "Salut {{first_name}}, voici {{app_url}}"},
        headers=auth_headers(admin),
    )
    guest = make_guest(db, "Léa", "Martin")

    validate(client, integration, guest)

    (mail,) = mails_to(sent_emails, guest)
    assert mail["subject"] == "Hello Léa Martin"
    assert "Salut Léa, voici" in mail["html_content"]
    assert 'href="http' in mail["html_content"]


def test_a_name_cannot_inject_html_into_the_welcome_mail(client, db, integration, sent_emails):
    guest = make_guest(db, "<img src=x onerror=alert(1)>", "X")

    validate(client, integration, guest)

    (mail,) = mails_to(sent_emails, guest)
    assert "<img" not in mail["html_content"]
    assert "&lt;img" in mail["html_content"]


def test_the_mail_carries_the_template_attachments(client, db, integration, sent_emails, monkeypatch):
    from app.models.email_template import EmailTemplateAttachment
    from app.services import email_template_service as module

    class FakeStorage:
        def download(self, reference):
            return b"%PDF-regles"

    monkeypatch.setattr(module, "R2StorageService", FakeStorage)
    db.add(
        EmailTemplateAttachment(
            template_key="welcome_member", filename="regles.pdf", content_type="application/pdf", size=11,
            file_reference="email-templates/welcome_member/regles.pdf",
        )
    )
    db.commit()
    guest = make_guest(db)

    validate(client, integration, guest)

    (mail,) = mails_to(sent_emails, guest)
    assert mail["attachments"] == [{"filename": "regles.pdf", "content": b"%PDF-regles"}]


def test_a_missing_attachment_file_does_not_stop_the_welcome_mail(client, db, integration, sent_emails, monkeypatch):
    from app.models.email_template import EmailTemplateAttachment
    from app.services import email_template_service as module

    class BrokenStorage:
        def download(self, reference):
            raise RuntimeError("bucket unreachable")

    monkeypatch.setattr(module, "R2StorageService", BrokenStorage)
    db.add(
        EmailTemplateAttachment(
            template_key="welcome_member", filename="x.pdf", content_type="application/pdf", size=1, file_reference="k",
        )
    )
    db.commit()
    guest = make_guest(db)

    response = validate(client, integration, guest)

    assert response.status_code == 200
    (mail,) = mails_to(sent_emails, guest)
    assert mail["attachments"] == []


# --- notice to the responsables ------------------------------------------------------------------------------


def test_the_secretariat_and_the_integration_leaders_are_told(client, db, integration, sent_emails):
    secretary = person_in(db, "Secrétariat")
    secretariat_leader = person_in(db, "Secrétariat", leader=True)
    integration_leader = person_in(db, "Intégration", leader=True)
    outsider = person_in(db, "Communication")
    guest = make_guest(db, "Camille", "Dupont")

    validate(client, integration, guest)

    notices = [m for m in sent_emails if "to-confirm" in (m["tags"] or [])]
    assert {m["to_email"] for m in notices} == {secretary.email, secretariat_leader.email, integration_leader.email}
    assert outsider.email not in {m["to_email"] for m in notices}
    assert all("Camille Dupont" in m["subject"] for m in notices)
    assert all(m["html_content"].count(f"{integration.first_name}") >= 1 for m in notices)  # says who validated


def test_a_plain_integration_member_is_not_a_responsable_to_confirm(client, db, integration, sent_emails):
    guest = make_guest(db)

    validate(client, integration, guest)

    assert [m for m in sent_emails if "to-confirm" in (m["tags"] or [])] == []


def test_the_admin_upgrade_route_sends_the_same_mails(client, db, sent_emails):
    admin = make_user(db, role="admin")
    secretary = person_in(db, "Secrétariat")
    guest = make_guest(db)

    client.post(f"/api/v1/users/{guest.id}/upgrade", headers=auth_headers(admin))

    assert len(mails_to(sent_emails, guest)) == 1
    assert len(mails_to(sent_emails, secretary)) == 1


# --- confirmation and mail 2 -------------------------------------------------------------------------------------


def confirm(client, actor, member):
    return client.post(f"/api/v1/integration/members/{member.id}/confirm", headers=auth_headers(actor))


def test_confirming_sends_the_second_welcome_mail_and_records_it(client, db, integration, sent_emails):
    member = make_user(db)

    response = confirm(client, integration, member)

    assert response.status_code == 200
    db.refresh(member)
    assert member.welcome_confirmed_at is not None
    (mail,) = mails_to(sent_emails, member)
    assert mail["subject"] == "Votre adhésion à Manssuétude est confirmée"
    assert "welcome_confirmed" in mail["tags"]
    (entry,) = db.query(AuditLog).all()
    assert (entry.action, entry.actor_id, entry.target_id) == ("user.membership_confirmed", integration.id, str(member.id))


def test_confirmation_happens_once(client, db, integration, sent_emails):
    member = make_user(db)

    first = confirm(client, integration, member)
    again = confirm(client, integration, member)

    assert (first.status_code, again.status_code) == (200, 409)
    assert len(mails_to(sent_emails, member)) == 1


def test_only_active_members_can_be_confirmed(client, db, integration):
    guest = make_guest(db)
    suspended = make_user(db, status="suspended")

    assert confirm(client, integration, guest).status_code == 409
    assert confirm(client, integration, suspended).status_code == 409
    assert confirm(client, integration, make_user(db)).status_code == 200


def test_the_secretariat_and_admins_can_confirm_but_not_plain_members(client, db):
    secretary = person_in(db, "Secrétariat")
    admin = make_user(db, role="admin")
    plain = make_user(db)

    assert confirm(client, secretary, make_user(db)).status_code == 200
    assert confirm(client, admin, make_user(db)).status_code == 200
    assert confirm(client, plain, make_user(db)).status_code == 403


def test_confirming_an_unknown_member_is_a_404(client, db, integration):
    class Ghost:
        id = uuid.uuid4()

    assert confirm(client, integration, Ghost()).status_code == 404


def test_the_second_mail_uses_its_own_template(client, db, integration, sent_emails):
    admin = make_user(db, role="admin")
    client.put(
        "/api/v1/email-templates/welcome_confirmed",
        json={"subject": "Confirmé, {{first_name}}", "body": "Cotisation à partir du mois prochain."},
        headers=auth_headers(admin),
    )
    member = make_user(db)

    confirm(client, integration, member)

    (mail,) = mails_to(sent_emails, member)
    assert mail["subject"] == f"Confirmé, {member.first_name}"
    assert "Cotisation à partir du mois prochain." in mail["html_content"]
