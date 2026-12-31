"""EM-074: a member sees their invitation requests, the answer of the Bureau and the reason of a
refusal, read from bureau.v_refus_invitations (EB-112), never who answered.

The test database has no schema bureau (it belongs to the EB): the fixture `refusals` creates
bureau.invitation_request_refusals and bureau.v_refus_invitations as the EB migration does
(supabase/migrations/202701010000_demandes_invitation.sql of Espace-Bureau), with SELECT on the
view only for em_api, then drops them.
"""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.models.invitation_request import InvitationRequest
from tests.conftest import auth_headers, make_user, test_engine
from tests.test_em023_acces_invite import make_session, now_paris

REASON = "La séance est déjà complète, proposez-le pour la suivante."

REFUSALS_SCHEMA = """
CREATE SCHEMA bureau;
CREATE TABLE bureau.invitation_request_refusals (
  request_id uuid PRIMARY KEY REFERENCES public.invitation_requests(id) ON DELETE CASCADE,
  reason text NOT NULL CHECK (btrim(reason) <> ''),
  refused_by uuid NOT NULL REFERENCES public.users(id),
  refused_at timestamptz NOT NULL DEFAULT now()
);
CREATE VIEW bureau.v_refus_invitations WITH (security_invoker = false) AS
SELECT f.request_id, f.reason, f.refused_at
FROM bureau.invitation_request_refusals f
JOIN public.invitation_requests r ON r.id = f.request_id
WHERE r.status = 'rejected';
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'em_api') THEN
    GRANT USAGE ON SCHEMA bureau TO em_api;
    GRANT SELECT ON bureau.v_refus_invitations TO em_api;
  END IF;
END
$$;
"""


@pytest.fixture
def refusals(db):
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))
        connection.execute(text(REFUSALS_SCHEMA))
    yield
    db.close()
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))


def make_request(db, member, session, status="pending", email="toto@example.com", days_ago=0):
    request = InvitationRequest(email=email, full_name="Toto Exemple", reason="Curieux",
                                session_id=session.id, requested_by=member.id, status=status,
                                created_at=datetime.utcnow() - timedelta(days=days_ago))
    if status != "pending":
        request.reviewed_at = datetime.utcnow()
    db.add(request)
    db.commit()
    return request


def refuse(request, refused_by, reason=REASON):
    with test_engine.begin() as connection:  # as the EB does
        connection.execute(
            text("INSERT INTO bureau.invitation_request_refusals (request_id, reason, refused_by) "
                 "VALUES (:r, :reason, :by)"),
            {"r": str(request.id), "reason": reason, "by": str(refused_by.id)},
        )


def my_requests(client, member):
    response = client.get("/api/v1/invites/requests/me", headers=auth_headers(member))
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_the_member_sees_the_answer_and_the_reason_of_a_refusal(client, db, refusals):
    member, bureau = make_user(db), make_user(db)
    session = make_session(db, now_paris() + timedelta(days=5))
    pending = make_request(db, member, session, days_ago=0)
    approved = make_request(db, member, session, status="approved", email="titi@example.com", days_ago=1)
    rejected = make_request(db, member, session, status="rejected", email="tata@example.com", days_ago=2)
    refuse(rejected, bureau)

    rows = my_requests(client, member)
    assert [r["id"] for r in rows] == [str(pending.id), str(approved.id), str(rejected.id)]  # newest first
    assert [r["status"] for r in rows] == ["pending", "approved", "rejected"]
    assert [r["refusalReason"] for r in rows] == [None, None, REASON]
    assert rows[0]["reviewedAt"] is None and rows[2]["reviewedAt"]
    assert rows[0]["sessionTitle"] == session.title
    for row in rows:  # never who answered
        assert not {"reviewedBy", "reviewedByName", "refusedBy"} & set(row)
        assert str(bureau.id) not in str(row)


def test_only_the_requests_of_the_connected_member(client, db, refusals):
    member, other, bureau = make_user(db), make_user(db), make_user(db)
    session = make_session(db, now_paris() + timedelta(days=5))
    refuse(make_request(db, other, session, status="rejected"), bureau, reason="Raison d'un autre membre")
    mine = make_request(db, member, session, email="titi@example.com")
    rows = my_requests(client, member)
    assert [r["id"] for r in rows] == [str(mine.id)]
    assert "Raison d'un autre membre" not in str(rows)


def test_without_the_view_the_list_still_answers(client, db):
    """Local or test database without the EB schemas, or a refusal from before EB-112."""
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=5))
    make_request(db, member, session, status="rejected")
    rows = my_requests(client, member)
    assert [(r["status"], r["refusalReason"]) for r in rows] == [("rejected", None)]


def test_a_guest_has_no_requests(client, db):
    # Refused either way: a guest outside the window of its session (401) or a guest (403).
    response = client.get("/api/v1/invites/requests/me", headers=auth_headers(make_user(db, role="guest")))
    assert response.status_code in (401, 403)


def test_the_admin_routes_are_gone(client, db):
    """EM-026: invitations and the answer to the requests are in the Espace Bureau (EB-037, EB-112)."""
    headers = auth_headers(make_user(db, role="super_admin"))
    some_id = "00000000-0000-0000-0000-000000000001"
    for method, path in [
        ("post", "/api/v1/invites"),
        ("get", "/api/v1/invites"),
        ("get", f"/api/v1/invites/{some_id}"),
        ("post", f"/api/v1/invites/{some_id}/cancel"),
        ("post", f"/api/v1/invites/guests/{some_id}/sessions"),
        ("get", "/api/v1/invites/requests"),
        ("get", f"/api/v1/invites/requests/{some_id}"),
        ("post", f"/api/v1/invites/requests/{some_id}/review"),
    ]:
        assert getattr(client, method)(path, headers=headers).status_code in (404, 405), path


def test_a_request_no_longer_mails_the_admins(client, db, resend):
    make_user(db, role="super_admin")
    member = make_user(db)
    session = make_session(db, now_paris() + timedelta(days=5))
    response = client.post(
        "/api/v1/invites/requests",
        json={"email": "nouveau@example.com", "fullName": "Nouveau Venu", "reason": "Curieux", "sessionId": str(session.id)},
        headers=auth_headers(member),
    )
    assert response.status_code == 200, response.text
    assert "reviewedBy" not in response.json()["data"]
    sent = str(resend.calls)
    assert resend.calls  # the confirmation to the member still goes
    assert "/admin/membres" not in sent and "Nouvelle demande d'invitation" not in sent
