"""EM-095 (API): the news feed. Anyone can read it; the Bureau, the commission leaders and admins publish."""
import uuid

import pytest

from app.models.commission import Commission, CommissionMember
from app.models.news_post import NewsPost
from app.models.notification import Notification
from tests.conftest import auth_headers, make_user

URL = "/api/v1/news"


def leader_of(db, name="Communication", status="active"):
    user = make_user(db)
    db.add(Commission(id=uuid.uuid4(), name=name, status=status, leader_id=user.id))
    db.commit()
    return user


def bureau_member(db):
    user = make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Bureau", status="active")
    db.add(commission)
    db.commit()
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=user.id))
    db.commit()
    return user


def publish(client, user, title="Assemblée générale", body="Rendez-vous samedi à 14h."):
    return client.post(URL, json={"title": title, "body": body}, headers=auth_headers(user))


def feed(client, viewer, **params):
    query = "&".join(f"{k}={v}" for k, v in params.items())
    return client.get(f"{URL}?{query}", headers=auth_headers(viewer)).json()["data"]


# --- who can publish -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["admin", "bureau", "leader"])
def test_admins_the_bureau_and_commission_leaders_can_publish(client, db, who):
    author = {"admin": lambda: make_user(db, role="admin"), "bureau": lambda: bureau_member(db), "leader": lambda: leader_of(db)}[who]()

    response = publish(client, author)

    assert response.status_code == 200, response.text
    assert response.json()["data"]["authorId"] == str(author.id)


def test_plain_members_and_commission_members_cannot_publish(client, db):
    plain = make_user(db)
    commission = Commission(id=uuid.uuid4(), name="Communication", status="active")
    db.add(commission)
    db.commit()
    member = make_user(db)
    db.add(CommissionMember(id=uuid.uuid4(), commission_id=commission.id, user_id=member.id))
    db.commit()

    assert publish(client, plain).status_code == 403
    assert publish(client, member).status_code == 403
    assert db.query(NewsPost).count() == 0


def test_the_leader_of_an_archived_commission_cannot_publish(client, db):
    assert publish(client, leader_of(db, status="archived")).status_code == 403


def test_guests_and_anonymous_cannot_publish_or_read(client, db):
    guest = make_user(db, role="guest")

    assert publish(client, guest).status_code in (401, 403)
    assert client.get(URL, headers=auth_headers(guest)).status_code in (401, 403)
    assert client.get(URL).status_code in (401, 403)


# --- reading --------------------------------------------------------------------------------------------------------


def test_every_member_reads_the_feed_newest_first(client, db):
    author = make_user(db, role="admin")
    publish(client, author, "Première")
    publish(client, author, "Seconde")

    data = feed(client, make_user(db))

    assert [p["title"] for p in data["data"]] == ["Seconde", "Première"]
    post = data["data"][0]
    assert {"id", "title", "body", "authorId", "authorName", "createdAt", "updatedAt"} <= post.keys()
    assert post["authorName"] == f"{author.first_name} {author.last_name}"


def test_the_feed_is_paginated(client, db):
    author = make_user(db, role="admin")
    for i in range(5):
        publish(client, author, f"Post {i}")

    page = feed(client, make_user(db), limit=2, page=3)

    assert page["total"] == 5 and page["totalPages"] == 3 and len(page["data"]) == 1


def test_a_deleted_author_leaves_the_post_with_their_name_kept(client, db):
    author = bureau_member(db)
    publish(client, author, "Annonce")
    name = f"{author.first_name} {author.last_name}"

    db.delete(author)
    db.commit()

    post = feed(client, make_user(db))["data"][0]
    assert post["title"] == "Annonce" and post["authorId"] is None and post["authorName"] == name


# --- validation --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [{"title": "", "body": "x"}, {"title": "x", "body": ""}, {"title": "x" * 151, "body": "x"}, {"title": "x", "body": "x" * 5001}, {"body": "x"}],
)
def test_invalid_posts_are_rejected(client, db, body):
    assert client.post(URL, json=body, headers=auth_headers(make_user(db, role="admin"))).status_code == 422


def test_text_is_stored_as_written_and_trimmed(client, db):
    admin = make_user(db, role="admin")

    publish(client, admin, "  <b>Titre</b>  ", "  Ligne 1\nLigne 2  ")

    post = feed(client, admin)["data"][0]
    assert post["title"] == "<b>Titre</b>" and post["body"] == "Ligne 1\nLigne 2"


# --- editing and deleting ----------------------------------------------------------------------------------------------


def test_the_author_edits_and_deletes_their_post(client, db):
    author = leader_of(db)
    post_id = publish(client, author).json()["data"]["id"]

    edited = client.patch(f"{URL}/{post_id}", json={"title": "Nouveau titre"}, headers=auth_headers(author))
    assert edited.status_code == 200 and edited.json()["data"]["title"] == "Nouveau titre"
    assert edited.json()["data"]["body"] == "Rendez-vous samedi à 14h."
    assert edited.json()["data"]["updatedAt"] >= edited.json()["data"]["createdAt"]

    assert client.delete(f"{URL}/{post_id}", headers=auth_headers(author)).status_code == 200
    assert db.query(NewsPost).count() == 0


def test_an_admin_can_moderate_any_post(client, db):
    post_id = publish(client, leader_of(db)).json()["data"]["id"]
    admin = make_user(db, role="admin")

    assert client.patch(f"{URL}/{post_id}", json={"body": "Corrigé"}, headers=auth_headers(admin)).status_code == 200
    assert client.delete(f"{URL}/{post_id}", headers=auth_headers(admin)).status_code == 200


def test_somebody_else_cannot_edit_or_delete_it(client, db):
    post_id = publish(client, leader_of(db)).json()["data"]["id"]
    other_leader = leader_of(db, name="Autre commission")
    plain = make_user(db)

    for person in (other_leader, plain):
        assert client.patch(f"{URL}/{post_id}", json={"title": "Piraté"}, headers=auth_headers(person)).status_code == 403
        assert client.delete(f"{URL}/{post_id}", headers=auth_headers(person)).status_code == 403
    assert db.query(NewsPost).one().title == "Assemblée générale"


def test_editing_or_deleting_an_unknown_post_is_a_404(client, db):
    admin = make_user(db, role="admin")

    assert client.patch(f"{URL}/{uuid.uuid4()}", json={"title": "x"}, headers=auth_headers(admin)).status_code == 404
    assert client.delete(f"{URL}/{uuid.uuid4()}", headers=auth_headers(admin)).status_code == 404


# --- announcing it ---------------------------------------------------------------------------------------------------------


def test_publishing_notifies_every_member_and_mails_those_who_want_it(client, db, sent_emails):
    author = make_user(db, role="admin")
    keeps, leaves = make_user(db), make_user(db)
    make_user(db, role="guest")
    client.put("/api/v1/notifications/preferences/news_post", json={"emailEnabled": False}, headers=auth_headers(leaves))

    publish(client, author, "Grande nouvelle", "Une longue annonce " * 40)

    mailed = {m["to_email"] for m in sent_emails}
    assert keeps.email in mailed and leaves.email not in mailed
    rows = db.query(Notification).filter_by(type="news_post").all()
    assert {r.user_id for r in rows} >= {keeps.id, leaves.id}
    assert all(r.title == "Grande nouvelle" and len(r.body) <= 300 for r in rows)


def test_the_mail_cannot_carry_html_from_the_post(client, db, sent_emails):
    author = make_user(db, role="admin")
    member = make_user(db)

    publish(client, author, "Titre", "<script>alert(1)</script>")

    mail = next(m for m in sent_emails if m["to_email"] == member.email)
    assert "<script>" not in mail["html_content"] and "&lt;script&gt;" in mail["html_content"]
