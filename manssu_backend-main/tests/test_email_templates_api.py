"""EM-048 / EM-049 (API): admins manage the content of the welcome mails and their attachments."""
import io
import uuid

import pytest

from app.models.audit_log import AuditLog
from app.models.email_template import EmailTemplateAttachment
from app.services import email_template_service as module
from tests.conftest import auth_headers, make_user

URL = "/api/v1/email-templates"


class FakeStorage:
    uploaded: list = []
    deleted: list = []

    def upload_upload_file(self, file, folder, owner_id):
        file.file.seek(0, 2)
        size = file.file.tell()
        file.file.seek(0)
        reference = f"{folder}/{owner_id}/{file.filename}"
        FakeStorage.uploaded.append(reference)
        return reference, size

    def delete_file(self, reference):
        FakeStorage.deleted.append(reference)


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    FakeStorage.uploaded, FakeStorage.deleted = [], []
    monkeypatch.setattr(module, "R2StorageService", FakeStorage)


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


def upload(client, admin, key="welcome_member", name="regles.pdf", content=b"%PDF-1.4 contenu", content_type="application/pdf"):
    return client.post(
        f"{URL}/{key}/attachments",
        files={"file": (name, io.BytesIO(content), content_type)},
        headers=auth_headers(admin),
    )


# --- reading ---------------------------------------------------------------------------------------------


def test_both_welcome_mails_are_listed_with_their_default_text(client, admin):
    response = client.get(URL, headers=auth_headers(admin))

    assert response.status_code == 200
    templates = {t["key"]: t for t in response.json()["data"]}
    assert set(templates) == {"welcome_member", "welcome_confirmed"}
    first = templates["welcome_member"]
    assert first["isDefault"] is True
    assert "{{first_name}}" in first["subject"]
    assert first["placeholders"] == ["first_name", "last_name", "app_url"]
    assert first["attachments"] == [] and first["updatedAt"] is None


def test_only_admins_can_read_or_edit(client, db):
    member = make_user(db)

    assert client.get(URL, headers=auth_headers(member)).status_code == 403
    assert client.put(f"{URL}/welcome_member", json={"subject": "x", "body": "y"}, headers=auth_headers(member)).status_code == 403
    assert client.get(URL).status_code in (401, 403)


def test_unknown_template_is_a_404(client, admin):
    headers = auth_headers(admin)

    assert client.get(f"{URL}/nope", headers=headers).status_code == 404
    assert client.put(f"{URL}/nope", json={"subject": "x", "body": "y"}, headers=headers).status_code == 404
    assert client.delete(f"{URL}/nope", headers=headers).status_code == 404
    assert client.get(f"{URL}/nope/preview", headers=headers).status_code == 404


# --- editing -----------------------------------------------------------------------------------------------


def test_editing_saves_the_text_and_says_who_and_when(client, db, admin):
    response = client.put(
        f"{URL}/welcome_member", json={"subject": "  Nouveau sujet  ", "body": "Nouveau texte"}, headers=auth_headers(admin)
    )

    assert response.status_code == 200
    template = client.get(f"{URL}/welcome_member", headers=auth_headers(admin)).json()["data"]
    assert (template["subject"], template["body"], template["isDefault"]) == ("Nouveau sujet", "Nouveau texte", False)
    assert template["updatedBy"] == admin.email and template["updatedAt"]


def test_editing_is_traced_without_storing_the_text(client, db, admin):
    client.put(f"{URL}/welcome_member", json={"subject": "Sujet", "body": "Texte confidentiel"}, headers=auth_headers(admin))
    client.put(f"{URL}/welcome_member", json={"subject": "Sujet 2", "body": "Autre"}, headers=auth_headers(admin))

    first, second = db.query(AuditLog).order_by(AuditLog.created_at).all()
    assert first.action == "email_template.updated" and first.before is None
    assert second.before == {"subject": "Sujet", "bodyLength": len("Texte confidentiel")}
    assert "Texte confidentiel" not in str(first.after) + str(second.before)


def test_invalid_content_is_rejected(client, admin):
    headers = auth_headers(admin)

    assert client.put(f"{URL}/welcome_member", json={"subject": "", "body": "x"}, headers=headers).status_code == 422
    assert client.put(f"{URL}/welcome_member", json={"subject": "x", "body": ""}, headers=headers).status_code == 422
    assert client.put(f"{URL}/welcome_member", json={"subject": "x" * 256, "body": "y"}, headers=headers).status_code == 422
    assert client.put(f"{URL}/welcome_member", json={"subject": "x", "body": "y" * 20001}, headers=headers).status_code == 422


def test_reset_brings_the_default_text_back_and_keeps_the_attachments(client, db, admin):
    headers = auth_headers(admin)
    client.put(f"{URL}/welcome_member", json={"subject": "Mien", "body": "Mon texte"}, headers=headers)
    upload(client, admin)

    response = client.delete(f"{URL}/welcome_member", headers=headers)

    data = response.json()["data"]
    assert data["isDefault"] is True and "{{first_name}}" in data["subject"]
    assert len(data["attachments"]) == 1


def test_preview_fills_the_placeholders_without_sending_anything(client, admin, sent_emails):
    client.put(
        f"{URL}/welcome_member", json={"subject": "Salut {{first_name}}", "body": "Ligne 1\n\nLigne 2 {{last_name}}"},
        headers=auth_headers(admin),
    )

    data = client.get(f"{URL}/welcome_member/preview", headers=auth_headers(admin)).json()["data"]

    assert data["subject"] == f"Salut {admin.first_name}"
    assert data["bodyHtml"].count("<p") == 2 and admin.last_name in data["bodyHtml"]
    assert sent_emails == []


def test_unknown_placeholders_are_left_as_written(client, admin):
    client.put(f"{URL}/welcome_member", json={"subject": "{{nope}}", "body": "{{nope}}"}, headers=auth_headers(admin))

    data = client.get(f"{URL}/welcome_member/preview", headers=auth_headers(admin)).json()["data"]

    assert data["subject"] == "{{nope}}" and "{{nope}}" in data["bodyHtml"]


def test_the_text_written_by_an_admin_is_escaped(client, admin):
    client.put(
        f"{URL}/welcome_member", json={"subject": "s", "body": "<script>alert(1)</script>"}, headers=auth_headers(admin)
    )

    data = client.get(f"{URL}/welcome_member/preview", headers=auth_headers(admin)).json()["data"]

    assert "<script>" not in data["bodyHtml"] and "&lt;script&gt;" in data["bodyHtml"]


# --- attachments ----------------------------------------------------------------------------------------------


def test_an_attachment_is_stored_and_listed(client, db, admin):
    response = upload(client, admin)

    assert response.status_code == 200
    assert response.json()["data"]["filename"] == "regles.pdf"
    assert FakeStorage.uploaded == ["email-templates/welcome_member/regles.pdf"]
    listed = client.get(f"{URL}/welcome_member", headers=auth_headers(admin)).json()["data"]["attachments"]
    assert [(a["filename"], a["contentType"], a["size"]) for a in listed] == [("regles.pdf", "application/pdf", 16)]
    assert db.query(AuditLog).filter_by(action="email_template.attachment_added").count() == 1


def test_attachments_of_one_template_do_not_leak_into_the_other(client, admin):
    upload(client, admin, key="welcome_confirmed", name="cotisation.pdf")

    first = client.get(f"{URL}/welcome_member", headers=auth_headers(admin)).json()["data"]["attachments"]
    second = client.get(f"{URL}/welcome_confirmed", headers=auth_headers(admin)).json()["data"]["attachments"]

    assert first == [] and [a["filename"] for a in second] == ["cotisation.pdf"]


@pytest.mark.parametrize(
    "name,content,content_type",
    [
        ("virus.exe", b"MZ....", "application/x-msdownload"),
        ("page.html", b"<script>", "text/html"),
        ("image.svg", b"<svg onload=alert(1)>", "image/svg+xml"),
    ],
)
def test_dangerous_file_types_are_refused(client, db, admin, name, content, content_type):
    response = upload(client, admin, name=name, content=content, content_type=content_type)

    assert response.status_code == 422
    assert FakeStorage.uploaded == [] and db.query(EmailTemplateAttachment).count() == 0


def test_empty_and_oversized_files_are_refused(client, admin):
    assert upload(client, admin, content=b"").status_code == 422
    assert upload(client, admin, content=b"x" * (5 * 1024 * 1024 + 1)).status_code == 422
    assert FakeStorage.uploaded == []


def test_five_attachments_at_most(client, admin):
    for i in range(5):
        assert upload(client, admin, name=f"f{i}.pdf").status_code == 200

    assert upload(client, admin, name="one-too-many.pdf").status_code == 422


def test_removing_an_attachment_deletes_the_row_and_the_file(client, db, admin):
    attachment_id = upload(client, admin).json()["data"]["id"]

    response = client.delete(f"{URL}/welcome_member/attachments/{attachment_id}", headers=auth_headers(admin))

    assert response.status_code == 200
    assert db.query(EmailTemplateAttachment).count() == 0
    assert FakeStorage.deleted == ["email-templates/welcome_member/regles.pdf"]


def test_a_failing_storage_delete_does_not_bring_the_row_back(client, db, admin, monkeypatch):
    attachment_id = upload(client, admin).json()["data"]["id"]

    class Broken(FakeStorage):
        def delete_file(self, reference):
            raise RuntimeError("bucket unreachable")

    monkeypatch.setattr(module, "R2StorageService", Broken)

    response = client.delete(f"{URL}/welcome_member/attachments/{attachment_id}", headers=auth_headers(admin))

    assert response.status_code == 200
    assert db.query(EmailTemplateAttachment).count() == 0


def test_removing_an_unknown_attachment_or_one_of_another_template_is_a_404(client, admin):
    attachment_id = upload(client, admin, key="welcome_member").json()["data"]["id"]
    headers = auth_headers(admin)

    assert client.delete(f"{URL}/welcome_member/attachments/{uuid.uuid4()}", headers=headers).status_code == 404
    assert client.delete(f"{URL}/welcome_confirmed/attachments/{attachment_id}", headers=headers).status_code == 404


def test_members_cannot_manage_attachments(client, db, admin):
    attachment_id = upload(client, admin).json()["data"]["id"]
    member = make_user(db)

    assert upload(client, member).status_code == 403
    assert client.delete(f"{URL}/welcome_member/attachments/{attachment_id}", headers=auth_headers(member)).status_code == 403
