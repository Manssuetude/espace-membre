"""EM-104 (API) and EM-134: the Bureau page, governance documents, and the closed Bureau commission."""
import io
import uuid
from datetime import date

import pytest

from app.models.audit_log import AuditLog
from app.models.commission import Commission, CommissionMember
from app.models.governance import GovernanceDocument, OfficeHolder
from app.services import governance_service as module
from app.services.bootstrap import ensure_bureau_commission
from tests.conftest import auth_headers, make_user

URL = "/api/v1/governance"
PDF = b"%PDF-1.4" + b"\x00" * 60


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


def bureau_member(db):
    user = make_user(db)
    commission = db.query(Commission).filter_by(name="Bureau").first()
    if commission is None:
        commission = Commission(id=uuid.uuid4(), name="Bureau", status="active", is_closed=True)
        db.add(commission)
        db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
    return user


def send(client, user, kind="general_assembly", title="PV de l'AG 2026", document_date="2026-11-20", content=PDF, name="pv.pdf"):
    return client.post(
        f"{URL}/documents",
        data={"kind": kind, "title": title, "documentDate": document_date},
        files={"file": (name, io.BytesIO(content), "application/octet-stream")},
        headers=auth_headers(user),
    )


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


# --- the Bureau page ----------------------------------------------------------------------------------------------


def test_the_page_lists_the_four_offices_empty_by_default(client, db):
    data = client.get(URL, headers=auth_headers(make_user(db))).json()["data"]

    assert [(o["office"], o["label"], o["holder"]) for o in data["offices"]] == [
        ("president", "Président", None), ("vice_president", "Vice-Président", None),
        ("secretary", "Secrétaire", None), ("treasurer", "Trésorier", None),
    ]


def test_an_admin_appoints_and_empties_an_office(client, db, admin):
    president = make_user(db)
    president.first_name, president.last_name = "Paul", "Président"
    db.commit()

    appointed = client.put(f"{URL}/offices/president", json={"userId": str(president.id), "since": "2026-09-01"}, headers=auth_headers(admin))

    assert appointed.status_code == 200
    holder = client.get(URL, headers=auth_headers(make_user(db))).json()["data"]["offices"][0]
    assert holder["holder"]["name"] == "Paul Président" and holder["since"] == "2026-09-01"

    client.put(f"{URL}/offices/president", json={"userId": None}, headers=auth_headers(admin))
    assert client.get(URL, headers=auth_headers(make_user(db))).json()["data"]["offices"][0]["holder"] is None


def test_appointments_are_traced_with_before_and_after(client, db, admin):
    first, second = make_user(db), make_user(db)
    client.put(f"{URL}/offices/treasurer", json={"userId": str(first.id)}, headers=auth_headers(admin))
    client.put(f"{URL}/offices/treasurer", json={"userId": str(second.id)}, headers=auth_headers(admin))

    one, two = db.query(AuditLog).order_by(AuditLog.created_at).all()
    assert one.action == "governance.office_set" and one.before == {"userId": None}
    assert two.before == {"userId": str(first.id)} and two.after == {"userId": str(second.id)}


def test_only_admins_appoint(client, db):
    member, candidate = make_user(db), make_user(db)

    assert client.put(f"{URL}/offices/president", json={"userId": str(candidate.id)}, headers=auth_headers(member)).status_code == 403
    assert client.put(f"{URL}/offices/president", json={"userId": str(candidate.id)}, headers=auth_headers(bureau_member(db))).status_code == 403
    assert db.query(OfficeHolder).count() == 0


@pytest.mark.parametrize("who", ["unknown", "guest", "suspended"])
def test_only_active_members_can_hold_an_office(client, db, admin, who):
    target = {"unknown": lambda: uuid.uuid4(), "guest": lambda: make_user(db, role="guest").id, "suspended": lambda: make_user(db, status="suspended").id}[who]()

    response = client.put(f"{URL}/offices/secretary", json={"userId": str(target)}, headers=auth_headers(admin))

    assert response.status_code == 422


def test_an_unknown_office_is_a_404(client, db, admin):
    assert client.put(f"{URL}/offices/janitor", json={"userId": None}, headers=auth_headers(admin)).status_code == 404


def test_a_holder_who_leaves_disappears_from_the_page(client, db, admin):
    holder = make_user(db)
    client.put(f"{URL}/offices/secretary", json={"userId": str(holder.id)}, headers=auth_headers(admin))
    holder.status = "left"
    db.commit()

    offices = client.get(URL, headers=auth_headers(make_user(db))).json()["data"]["offices"]

    assert next(o for o in offices if o["office"] == "secretary")["holder"] is None


def test_the_page_lists_the_leader_of_each_active_commission(client, db):
    leader = make_user(db)
    leader.first_name, leader.last_name = "Lea", "Cheffe"
    db.commit()
    db.add(Commission(id=uuid.uuid4(), name="Communication", status="active", leader_id=leader.id))
    db.add(Commission(id=uuid.uuid4(), name="Sans chef", status="active"))
    db.add(Commission(id=uuid.uuid4(), name="Archivée", status="archived", leader_id=leader.id))
    db.commit()

    leaders = client.get(URL, headers=auth_headers(make_user(db))).json()["data"]["commissionLeaders"]

    assert [(c["commissionName"], c["leader"]["name"] if c["leader"] else None) for c in leaders] == [("Communication", "Lea Cheffe"), ("Sans chef", None)]


def test_guests_and_anonymous_cannot_read_the_page(client, db):
    assert client.get(URL, headers=auth_headers(make_user(db, role="guest"))).status_code in (401, 403)
    assert client.get(URL).status_code in (401, 403)


# --- documents -----------------------------------------------------------------------------------------------------


def test_the_bureau_and_admins_add_a_pdf(client, db, admin):
    for who in (bureau_member(db), admin):
        response = send(client, who, kind="bureau_minutes", title=f"CR de {who.id}")
        assert response.status_code == 200, response.text

    assert db.query(GovernanceDocument).count() == 2 and len(FakeStorage.uploaded) == 2
    assert all(key.startswith("governance/bureau_minutes/") for key in FakeStorage.uploaded)


def test_plain_members_cannot_add_or_delete(client, db, admin):
    document_id = send(client, admin).json()["data"]["id"]
    member = make_user(db)

    assert send(client, member).status_code == 403
    assert client.delete(f"{URL}/documents/{document_id}", headers=auth_headers(member)).status_code == 403
    assert db.query(GovernanceDocument).count() == 1


@pytest.mark.parametrize("content,name", [(b"not a pdf", "a.pdf"), (b"MZ" + b"\x00" * 30, "x.exe"), (b"<html>", "x.html"), (b"", "empty.pdf")])
def test_only_real_pdfs_are_accepted(client, db, admin, content, name):
    response = send(client, admin, content=content, name=name)

    assert response.status_code == 422 and FakeStorage.uploaded == []


def test_oversized_pdfs_are_refused(client, db, admin):
    assert send(client, admin, content=PDF + b"\x00" * (10 * 1024 * 1024)).status_code == 422


def test_invalid_form_values_are_rejected(client, db, admin):
    assert send(client, admin, kind="secret_minutes").status_code == 422
    assert send(client, admin, title="").status_code == 422
    assert send(client, admin, document_date="not a date").status_code == 422


def test_assembly_minutes_are_for_every_member_bureau_minutes_are_not(client, db, admin):
    send(client, admin, kind="general_assembly", title="PV AG")
    send(client, admin, kind="bureau_minutes", title="CR Bureau")

    as_member = client.get(f"{URL}/documents", headers=auth_headers(make_user(db))).json()["data"]
    as_bureau = client.get(f"{URL}/documents", headers=auth_headers(bureau_member(db))).json()["data"]
    as_admin = client.get(f"{URL}/documents", headers=auth_headers(admin)).json()["data"]

    assert [d["title"] for d in as_member["data"]] == ["PV AG"]
    assert sorted(d["title"] for d in as_bureau["data"]) == ["CR Bureau", "PV AG"]
    assert as_admin["total"] == 2


def test_a_member_cannot_reach_bureau_minutes_by_filtering(client, db, admin):
    send(client, admin, kind="bureau_minutes", title="CR Bureau")

    data = client.get(f"{URL}/documents?kind=bureau_minutes", headers=auth_headers(make_user(db))).json()["data"]

    assert data["data"] == [] and data["total"] == 0


def test_documents_are_newest_first_with_a_signed_link(client, db, admin):
    send(client, admin, title="Ancien", document_date="2025-01-10")
    send(client, admin, title="Récent", document_date="2026-06-10")

    docs = client.get(f"{URL}/documents", headers=auth_headers(admin)).json()["data"]["data"]

    assert [d["title"] for d in docs] == ["Récent", "Ancien"]
    assert docs[0]["url"].startswith("https://signed.example.com/governance/") and docs[0]["kindLabel"] == "PV d'assemblée générale"


def test_documents_are_paginated(client, db, admin):
    for i in range(5):
        send(client, admin, title=f"PV {i}", document_date=f"2026-0{i + 1}-01")

    page = client.get(f"{URL}/documents?limit=2&page=3", headers=auth_headers(admin)).json()["data"]

    assert page["total"] == 5 and page["totalPages"] == 3 and len(page["data"]) == 1


def test_adding_and_removing_a_document_are_traced(client, db, admin):
    document_id = send(client, admin, title="PV AG").json()["data"]["id"]

    removed = client.delete(f"{URL}/documents/{document_id}", headers=auth_headers(admin))

    assert removed.status_code == 200
    assert db.query(GovernanceDocument).count() == 0 and len(FakeStorage.deleted) == 1
    added, deleted = db.query(AuditLog).order_by(AuditLog.created_at).all()
    assert (added.action, added.target_id) == ("governance.document_added", document_id)
    assert deleted.action == "governance.document_removed" and deleted.target_label == "PV AG"


def test_removing_an_unknown_document_is_a_404(client, db, admin):
    assert client.delete(f"{URL}/documents/{uuid.uuid4()}", headers=auth_headers(admin)).status_code == 404


# --- EM-134: the closed Bureau commission -------------------------------------------------------------------------------


def test_the_bureau_commission_is_created_closed(db):
    commission = ensure_bureau_commission(db)

    assert commission.name == "Bureau" and commission.is_closed is True and commission.status == "active"
    assert db.query(Commission).count() == 1


def test_running_it_twice_changes_nothing(db):
    first = ensure_bureau_commission(db)
    second = ensure_bureau_commission(db)

    assert first.id == second.id and db.query(Commission).count() == 1


def test_an_existing_bureau_is_kept_and_closed(db):
    existing = Commission(id=uuid.uuid4(), name="Bureau élargi", status="active", is_closed=False)
    db.add(existing)
    db.commit()

    commission = ensure_bureau_commission(db)

    assert commission.id == existing.id and commission.name == "Bureau élargi" and commission.is_closed is True
    assert db.query(Commission).count() == 1
