"""EM-011: admin audit trail. Who did what to whom and when, written in the same transaction
as the action, readable by admins only, never editable through the API."""
import uuid

from app.models.audit_log import AuditLog
from app.services.audit_service import AuditAction, AuditService
from tests.conftest import auth_headers, make_user


def entries(db, **filters):
    return db.query(AuditLog).filter_by(**filters).order_by(AuditLog.created_at).all()


# --- actions are traced ----------------------------------------------------------------------


def test_suspending_a_member_is_traced_with_before_and_after(client, db):
    admin = make_user(db, role="admin")
    member = make_user(db)

    response = client.post(f"/api/v1/users/{member.id}/suspend", headers=auth_headers(admin))

    assert response.status_code == 200
    (entry,) = entries(db, action=AuditAction.USER_SUSPENDED)
    assert entry.actor_id == admin.id
    assert entry.actor_label == admin.email
    assert entry.target_type == "user"
    assert entry.target_id == str(member.id)
    assert entry.target_label == member.email
    assert entry.before == {"status": "active"}
    assert entry.after == {"status": "suspended"}
    assert entry.created_at is not None


def test_reactivating_a_member_is_traced(client, db):
    admin = make_user(db, role="admin")
    member = make_user(db, status="suspended")

    client.post(f"/api/v1/users/{member.id}/unsuspend", headers=auth_headers(admin))

    (entry,) = entries(db, action=AuditAction.USER_REACTIVATED)
    assert entry.before == {"status": "suspended"}
    assert entry.after == {"status": "active"}


def test_promoting_a_guest_is_traced(client, db):
    admin = make_user(db, role="admin")
    guest = make_user(db, role="guest")

    client.post(f"/api/v1/users/{guest.id}/upgrade", headers=auth_headers(admin))

    (entry,) = entries(db, action=AuditAction.USER_PROMOTED)
    assert entry.before == {"role": "guest"}
    assert entry.after == {"role": "member"}


def test_changing_role_and_status_through_update_is_traced(client, db):
    admin = make_user(db, role="super_admin")
    member = make_user(db)

    client.patch(
        f"/api/v1/users/{member.id}",
        json={"role": "admin", "status": "suspended"},
        headers=auth_headers(admin),
    )

    (entry,) = entries(db, action=AuditAction.USER_UPDATED)
    assert entry.before == {"role": "member", "status": "active"}
    assert entry.after == {"role": "admin", "status": "suspended"}


def test_profile_edits_are_traced_without_storing_personal_values(client, db):
    admin = make_user(db, role="admin")
    member = make_user(db)

    client.patch(
        f"/api/v1/users/{member.id}",
        json={"phone": "0611223344", "address": "12 rue des Lilas"},
        headers=auth_headers(admin),
    )

    (entry,) = entries(db, action=AuditAction.USER_UPDATED)
    assert sorted(entry.after["changedFields"]) == ["address", "phone"]
    assert "0611223344" not in str(entry.before) + str(entry.after)
    assert "12 rue des Lilas" not in str(entry.before) + str(entry.after)


def test_update_that_changes_nothing_leaves_no_entry(client, db):
    admin = make_user(db, role="admin")
    member = make_user(db)

    client.patch(f"/api/v1/users/{member.id}", json={}, headers=auth_headers(admin))

    assert entries(db, action=AuditAction.USER_UPDATED) == []


def test_creating_a_user_is_traced(client, db, monkeypatch):
    from app.services.email_service import ResendEmailService

    monkeypatch.setattr(ResendEmailService, "send_welcome_email", lambda self, **kw: True)
    admin = make_user(db, role="admin")

    response = client.post(
        "/api/v1/users",
        json={"email": "new.person@example.com", "firstName": "New", "lastName": "Person", "role": "member"},
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    (entry,) = entries(db, action=AuditAction.USER_CREATED)
    assert entry.target_label == "new.person@example.com"
    assert entry.after == {"role": "member", "status": "active"}


def test_deleting_a_user_is_traced_and_keeps_the_identity(client, db):
    admin = make_user(db, role="admin")
    member = make_user(db)
    member_id, member_email = str(member.id), member.email

    response = client.delete(f"/api/v1/users/{member_id}", headers=auth_headers(admin))

    assert response.status_code == 200
    (entry,) = entries(db, action=AuditAction.USER_DELETED)
    assert entry.target_id == member_id
    assert entry.target_label == member_email
    assert entry.before == {"role": "member", "status": "active"}


def test_refused_action_leaves_no_entry(client, db):
    admin = make_user(db, role="admin")
    other_admin = make_user(db, role="super_admin")

    response = client.post(f"/api/v1/users/{other_admin.id}/suspend", headers=auth_headers(admin))

    assert response.status_code == 403
    assert db.query(AuditLog).count() == 0


def test_entries_survive_the_deletion_of_their_actor(client, db):
    boss = make_user(db, role="super_admin")
    member = make_user(db)
    client.post(f"/api/v1/users/{member.id}/suspend", headers=auth_headers(boss))

    db.delete(boss)
    db.commit()

    (entry,) = entries(db, action=AuditAction.USER_SUSPENDED)
    assert entry.actor_id is None
    assert entry.actor_label == boss.email


# --- reading the trail --------------------------------------------------------------------------


def seed(db):
    actor = make_user(db, role="admin")
    first, second = make_user(db), make_user(db)
    service = AuditService(db)
    service.record(actor, AuditAction.USER_SUSPENDED, "user", str(first.id), target_label=first.email)
    service.record(actor, AuditAction.USER_REACTIVATED, "user", str(first.id), target_label=first.email)
    service.record(actor, AuditAction.USER_SUSPENDED, "user", str(second.id), target_label=second.email)
    db.commit()
    return actor, first, second


def test_admin_reads_the_trail_newest_first(client, db):
    actor, first, second = seed(db)

    response = client.get("/api/v1/audit-log", headers=auth_headers(actor))

    assert response.status_code == 200
    page = response.json()["data"]
    assert page["total"] == 3
    assert [row["targetId"] for row in page["data"]][0] == str(second.id)
    row = page["data"][0]
    assert {"id", "action", "actorId", "actorLabel", "targetType", "targetId", "targetLabel", "before", "after", "createdAt"} <= row.keys()


def test_trail_filters_by_member(client, db):
    actor, first, _ = seed(db)

    page = client.get(f"/api/v1/audit-log?targetId={first.id}", headers=auth_headers(actor)).json()["data"]

    assert page["total"] == 2
    assert {row["targetId"] for row in page["data"]} == {str(first.id)}


def test_trail_filters_by_action_type(client, db):
    actor, *_ = seed(db)

    page = client.get(
        f"/api/v1/audit-log?action={AuditAction.USER_REACTIVATED}", headers=auth_headers(actor)
    ).json()["data"]

    assert page["total"] == 1


def test_trail_filters_by_actor(client, db):
    actor, *_ = seed(db)
    stranger = make_user(db, role="admin")
    AuditService(db).record(stranger, AuditAction.USER_DELETED, "user", str(uuid.uuid4()))
    db.commit()

    page = client.get(f"/api/v1/audit-log?actorId={stranger.id}", headers=auth_headers(actor)).json()["data"]

    assert page["total"] == 1


def test_trail_is_paginated(client, db):
    actor, *_ = seed(db)

    page = client.get("/api/v1/audit-log?limit=2&page=2", headers=auth_headers(actor)).json()["data"]

    assert page["total"] == 3
    assert len(page["data"]) == 1
    assert page["totalPages"] == 2


def test_members_cannot_read_the_trail(client, db):
    seed(db)
    member = make_user(db)

    assert client.get("/api/v1/audit-log", headers=auth_headers(member)).status_code == 403


def test_trail_cannot_be_modified_through_the_api(client, db):
    actor, *_ = seed(db)
    headers = auth_headers(actor)
    some_id = str(db.query(AuditLog).first().id)

    assert client.delete(f"/api/v1/audit-log/{some_id}", headers=headers).status_code in (404, 405)
    assert client.patch(f"/api/v1/audit-log/{some_id}", json={"action": "x"}, headers=headers).status_code in (404, 405)
    assert client.post("/api/v1/audit-log", json={"action": "x"}, headers=headers).status_code in (404, 405)
    assert db.query(AuditLog).count() == 3
