"""EM-103 (API): the page of a commission, its ongoing work and media, and closed commissions (the Bureau)."""
import io
import uuid

import pytest

from app.models.commission import Commission, CommissionMember
from app.models.commission_page import CommissionMedia, CommissionWork
from app.services import commission_page_service as module
from tests.conftest import auth_headers, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
PDF = b"%PDF-1.4" + b"\x00" * 40


class FakeStorage:
    uploaded: list = []
    deleted: list = []

    def upload_upload_file(self, file, folder, owner_id):
        file.file.seek(0, 2)
        size = file.file.tell()
        file.file.seek(0)
        key = f"{folder}/{owner_id}/{file.filename}"
        FakeStorage.uploaded.append(key)
        return key, size

    def generate_signed_url(self, reference):
        return f"https://signed.example.com/{reference}"

    def delete_file(self, reference):
        FakeStorage.deleted.append(reference)


@pytest.fixture(autouse=True)
def fake_storage(monkeypatch):
    FakeStorage.uploaded, FakeStorage.deleted = [], []
    monkeypatch.setattr(module, "R2StorageService", FakeStorage)


def make_commission(db, name="Communication", leader=None, members=(), status="active", closed=False, description="Notre mission"):
    commission = Commission(
        id=uuid.uuid4(), name=name, status=status, leader_id=leader.id if leader else None, is_closed=closed, description=description
    )
    db.add(commission)
    db.commit()
    for member in members:
        db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id))
    db.commit()
    return commission


def page(client, viewer, commission):
    return client.get(f"/api/v1/commissions/{commission.id}/page", headers=auth_headers(viewer))


def upload(client, user, commission, content=PNG, name="photo.png", title="Une photo"):
    return client.post(
        f"/api/v1/commissions/{commission.id}/media",
        data={"title": title},
        files={"file": (name, io.BytesIO(content), "application/octet-stream")},
        headers=auth_headers(user),
    )


# --- the page --------------------------------------------------------------------------------------------------------


def test_every_member_reads_the_page_of_an_open_commission(client, db):
    leader, member = make_user(db), make_user(db)
    leader.first_name, leader.last_name = "Lea", "Cheffe"
    db.commit()
    commission = make_commission(db, leader=leader, members=[member, leader])

    data = page(client, make_user(db), commission).json()["data"]

    assert (data["name"], data["description"], data["isClosed"], data["canManage"]) == ("Communication", "Notre mission", False, False)
    assert data["leader"]["name"] == "Lea Cheffe"
    assert {m["id"]: m["isLeader"] for m in data["members"]} == {str(leader.id): True, str(member.id): False}
    assert data["works"] == [] and data["media"] == []


def test_the_page_carries_no_contact_details(client, db):
    member = make_user(db)
    member.phone = "0611223344"
    db.commit()
    commission = make_commission(db, members=[member])

    assert "0611223344" not in page(client, make_user(db), commission).text and member.email not in page(client, make_user(db), commission).text


def test_inactive_members_are_not_listed(client, db):
    active, gone = make_user(db), make_user(db, status="left")
    commission = make_commission(db, members=[active, gone])

    members = page(client, make_user(db), commission).json()["data"]["members"]

    assert [m["id"] for m in members] == [str(active.id)]


def test_an_unknown_or_archived_commission_is_a_404_for_members(client, db):
    archived = make_commission(db, status="archived")

    assert page(client, make_user(db), archived).status_code == 404
    assert client.get(f"/api/v1/commissions/{uuid.uuid4()}/page", headers=auth_headers(make_user(db))).status_code == 404
    assert page(client, make_user(db, role="admin"), archived).status_code == 200


def test_guests_and_anonymous_have_no_access(client, db):
    commission = make_commission(db)

    assert page(client, make_user(db, role="guest"), commission).status_code in (401, 403)
    assert client.get(f"/api/v1/commissions/{commission.id}/page").status_code in (401, 403)


# --- closed commissions ---------------------------------------------------------------------------------------------


def test_a_closed_commission_is_private_to_its_people_and_the_admins(client, db):
    leader, member, outsider, admin = make_user(db), make_user(db), make_user(db), make_user(db, role="admin")
    bureau = make_commission(db, "Bureau", leader=leader, members=[member], closed=True)

    assert page(client, leader, bureau).status_code == 200
    assert page(client, member, bureau).status_code == 200
    assert page(client, admin, bureau).status_code == 200
    assert page(client, outsider, bureau).status_code == 404  # it does not even reveal that it exists


def test_only_admins_close_or_reopen_a_commission(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)
    url = f"/api/v1/commissions/{commission.id}/closed"

    assert client.put(url, json={"isClosed": True}, headers=auth_headers(leader)).status_code == 403
    assert client.put(url, json={"isClosed": True}, headers=auth_headers(make_user(db, role="admin"))).status_code == 200
    db.refresh(commission)
    assert commission.is_closed is True
    assert client.put(f"/api/v1/commissions/{uuid.uuid4()}/closed", json={"isClosed": True}, headers=auth_headers(make_user(db, role="admin"))).status_code == 404


def test_nobody_can_apply_to_a_closed_commission(client, db):
    applicant = make_user(db)
    bureau = make_commission(db, "Bureau", closed=True)

    response = client.post(f"/api/v1/commissions/{bureau.id}/apply", json={"reason": "Je suis motivé"}, headers=auth_headers(applicant))

    assert response.status_code == 400
    assert "closed" in response.text.lower()


def test_applying_to_an_open_commission_still_works(client, db):
    applicant = make_user(db)
    open_commission = make_commission(db)

    response = client.post(f"/api/v1/commissions/{open_commission.id}/apply", json={"reason": "Je suis motivé"}, headers=auth_headers(applicant))

    assert response.status_code == 200, response.text


# --- ongoing work ---------------------------------------------------------------------------------------------------


def work(client, user, commission, **body):
    payload = {"title": "Refonte du site", "status": "in_progress"}
    payload.update(body)
    return client.post(f"/api/v1/commissions/{commission.id}/works", json=payload, headers=auth_headers(user))


def test_the_leader_adds_edits_and_removes_work(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)

    created = work(client, leader, commission, description="Nouvelle maquette", dueDate="2027-03-01")
    work_id = created.json()["data"]["id"]
    assert created.status_code == 200 and created.json()["data"]["dueDate"] == "2027-03-01"

    edited = client.patch(f"/api/v1/commissions/{commission.id}/works/{work_id}", json={"status": "done"}, headers=auth_headers(leader))
    assert edited.json()["data"]["status"] == "done" and edited.json()["data"]["title"] == "Refonte du site"

    assert client.delete(f"/api/v1/commissions/{commission.id}/works/{work_id}", headers=auth_headers(leader)).status_code == 200
    assert db.query(CommissionWork).count() == 0


def test_work_is_listed_in_progress_first_then_by_due_date(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)
    work(client, leader, commission, title="Fini", status="done")
    work(client, leader, commission, title="Plus tard", status="planned", dueDate="2027-06-01")
    work(client, leader, commission, title="En cours tardif", status="in_progress", dueDate="2027-05-01")
    work(client, leader, commission, title="En cours tôt", status="in_progress", dueDate="2027-02-01")
    work(client, leader, commission, title="En cours sans date", status="in_progress")

    titles = [w["title"] for w in page(client, leader, commission).json()["data"]["works"]]

    assert titles == ["En cours tôt", "En cours tardif", "En cours sans date", "Plus tard", "Fini"]


def test_admins_can_manage_any_commission_but_members_cannot(client, db):
    leader, member = make_user(db), make_user(db)
    commission = make_commission(db, leader=leader, members=[member])

    assert work(client, make_user(db, role="admin"), commission).status_code == 200
    assert work(client, member, commission).status_code == 403
    assert work(client, make_user(db, role="admin"), make_commission(db, "Autre", closed=True)).status_code == 200
    assert db.query(CommissionWork).count() == 2


def test_another_commissions_leader_cannot_manage_this_one(client, db):
    commission = make_commission(db)
    other_leader = make_user(db)
    make_commission(db, "Autre", leader=other_leader)

    assert work(client, other_leader, commission).status_code == 403


def test_the_page_tells_who_can_manage_it(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)

    assert page(client, leader, commission).json()["data"]["canManage"] is True
    assert page(client, make_user(db, role="admin"), commission).json()["data"]["canManage"] is True


@pytest.mark.parametrize(
    "body",
    [{"title": ""}, {"title": "x" * 151}, {"title": "ok", "status": "later"}, {"title": "ok", "description": "x" * 2001}, {"title": "ok", "dueDate": "not a date"}],
)
def test_invalid_work_is_rejected(client, db, body):
    leader = make_user(db)

    assert work(client, leader, make_commission(db, leader=leader), **body).status_code == 422


def test_editing_a_work_of_another_commission_is_a_404(client, db):
    leader = make_user(db)
    mine, other = make_commission(db, leader=leader), make_commission(db, "Autre", leader=leader)
    work_id = work(client, leader, other).json()["data"]["id"]

    response = client.patch(f"/api/v1/commissions/{mine.id}/works/{work_id}", json={"title": "x"}, headers=auth_headers(leader))

    assert response.status_code == 404


# --- media ----------------------------------------------------------------------------------------------------------


def test_the_leader_adds_a_picture_and_a_pdf(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)

    assert upload(client, leader, commission, PNG, "a.png", "Photo").status_code == 200
    assert upload(client, leader, commission, PDF, "b.pdf", "Compte rendu").status_code == 200

    media = page(client, make_user(db), commission).json()["data"]["media"]
    assert {(m["kind"], m["title"]) for m in media} == {("image", "Photo"), ("document", "Compte rendu")}
    assert all(m["url"].startswith("https://signed.example.com/commissions/") for m in media)
    assert FakeStorage.uploaded and all(f"/{commission.id}/" in key for key in FakeStorage.uploaded)


@pytest.mark.parametrize("content,name", [(b"plain text", "a.png"), (b"<svg onload=alert(1)>", "x.svg"), (b"GIF89a" + b"\x00" * 30, "x.gif"), (b"MZ" + b"\x00" * 40, "x.exe"), (b"", "e.png")])
def test_other_file_types_are_refused_whatever_their_name(client, db, content, name):
    leader = make_user(db)

    response = upload(client, leader, make_commission(db, leader=leader), content, name)

    assert response.status_code == 422 and FakeStorage.uploaded == []


def test_oversized_files_are_refused(client, db):
    leader = make_user(db)

    assert upload(client, leader, make_commission(db, leader=leader), PNG + b"\x00" * (5 * 1024 * 1024)).status_code == 422


def test_links_must_be_https(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)
    url = f"/api/v1/commissions/{commission.id}/media/link"

    ok = client.post(url, json={"title": "Notre site", "url": "https://example.com/page"}, headers=auth_headers(leader))
    bad = client.post(url, json={"title": "x", "url": "javascript:alert(1)"}, headers=auth_headers(leader))
    http = client.post(url, json={"title": "x", "url": "http://example.com"}, headers=auth_headers(leader))

    assert ok.status_code == 200 and ok.json()["data"]["url"] == "https://example.com/page" and ok.json()["data"]["kind"] == "link"
    assert bad.status_code == 422 and http.status_code == 422


def test_twenty_media_at_most(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)
    for i in range(20):
        db.add(CommissionMedia(commission_id=commission.id, kind="link", title=f"L{i}", url="https://example.com"))
    db.commit()

    assert upload(client, leader, commission).status_code == 422


def test_removing_media_deletes_the_row_and_the_file(client, db):
    leader = make_user(db)
    commission = make_commission(db, leader=leader)
    media_id = upload(client, leader, commission).json()["data"]["id"]

    response = client.delete(f"/api/v1/commissions/{commission.id}/media/{media_id}", headers=auth_headers(leader))

    assert response.status_code == 200
    assert db.query(CommissionMedia).count() == 0 and len(FakeStorage.deleted) == 1


def test_members_cannot_add_or_remove_media(client, db):
    leader, member = make_user(db), make_user(db)
    commission = make_commission(db, leader=leader, members=[member])
    media_id = upload(client, leader, commission).json()["data"]["id"]

    assert upload(client, member, commission).status_code == 403
    assert client.delete(f"/api/v1/commissions/{commission.id}/media/{media_id}", headers=auth_headers(member)).status_code == 403
    assert db.query(CommissionMedia).count() == 1


def test_deleting_a_commission_removes_its_work_and_media(client, db):
    admin, leader = make_user(db, role="super_admin"), make_user(db)  # deleting a commission is a super admin action
    commission = make_commission(db, leader=leader)
    work(client, leader, commission)
    upload(client, leader, commission)

    response = client.delete(f"/api/v1/commissions/{commission.id}", headers=auth_headers(admin))

    assert response.status_code == 200
    assert db.query(CommissionWork).count() == 0 and db.query(CommissionMedia).count() == 0
