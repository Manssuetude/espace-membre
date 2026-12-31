"""COM-013: the bell of the Espace Membre. The 20 latest notifications that target the EM
('em' or 'both'), the member's own only; marking one or all of them as read; and the rows the EM
writes for the Bureau (source_app 'em', target_app 'eb', page of the EB in link_eb)."""
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.models.notification import Notification
from app.services.notification_service import notify_bureau
from tests.conftest import TestSessionLocal, auth_headers, make_user
from tests.test_em023_acces_invite import invite, make_session, now_paris

PATH = "/api/v1/notifications"
NOW = datetime.now(timezone.utc)


def notify(db, person, title, target="em", link="/sessions", minutes_ago=0, read=False):
    row = Notification(
        recipient_id=person.id, domain="sessions", type="essai", title=title, link=link,
        target_app=target, link_eb="/journal" if target != "em" else None,
        created_at=NOW - timedelta(minutes=minutes_ago), read_at=NOW if read else None,
    )
    db.add(row)
    db.commit()
    return row.id


def read_at(db, notification_id):
    db.expire_all()
    return db.get(Notification, notification_id).read_at


def test_la_cloche_montre_les_notifications_de_l_em_et_les_deux(client, db):
    person = make_user(db)
    notify(db, person, "Pour l'EM", minutes_ago=3)
    notify(db, person, "Pour les deux", target="both", minutes_ago=2)
    notify(db, person, "Pour l'EB", target="eb", minutes_ago=1)
    notify(db, make_user(db), "À quelqu'un d'autre")
    seen = client.get(PATH, headers=auth_headers(person)).json()
    assert [item["title"] for item in seen["items"]] == ["Pour les deux", "Pour l'EM"]
    assert seen["unreadCount"] == 2
    item = seen["items"][1]
    assert item["link"] == "/sessions" and item["readAt"] is None and "createdAt" in item
    assert "linkEb" not in item and "recipientId" not in item


def test_les_vingt_dernieres_et_le_compte_des_non_lues(client, db):
    person = make_user(db)
    for minute in range(25):
        notify(db, person, f"N{minute}", minutes_ago=minute, read=minute % 2 == 1)
    seen = client.get(PATH, headers=auth_headers(person)).json()
    assert len(seen["items"]) == 20 and seen["items"][0]["title"] == "N0"
    assert seen["unreadCount"] == 13


def test_un_lien_qui_sort_de_l_em_n_est_pas_rendu(client, db):
    person = make_user(db)
    for link in ("https://exemple.test", "//exemple.test", "/\\exemple.test", None):
        notify(db, person, str(link), link=link)
    notify(db, person, "Candidature", link="/association/commissions/c1?candidature=a1")
    links = {item["title"]: item["link"] for item in client.get(PATH, headers=auth_headers(person)).json()["items"]}
    assert links.pop("Candidature") == "/association/commissions/c1?candidature=a1"
    assert set(links.values()) == {None}


def test_marquer_une_notification_comme_lue(client, db):
    person = make_user(db)
    first, second = notify(db, person, "Une"), notify(db, person, "Deux")
    response = client.post(f"{PATH}/{first}/read", headers=auth_headers(person))
    assert response.status_code == 204
    date = read_at(db, first)
    assert date is not None and read_at(db, second) is None
    # A second click keeps the first date.
    client.post(f"{PATH}/{first}/read", headers=auth_headers(person))
    assert read_at(db, first) == date


def test_on_ne_marque_ni_celle_d_un_autre_ni_celle_de_l_eb(client, db):
    person, other = make_user(db), make_user(db)
    theirs, for_eb = notify(db, other, "Autre"), notify(db, person, "EB", target="eb")
    for notification in (theirs, for_eb, uuid.uuid4()):
        assert client.post(f"{PATH}/{notification}/read", headers=auth_headers(person)).status_code == 404
    assert read_at(db, theirs) is None and read_at(db, for_eb) is None


def test_tout_marquer_ne_touche_pas_une_notification_arrivee_entre_temps(client, db):
    person, other = make_user(db), make_user(db)
    old = notify(db, person, "Ancienne", minutes_ago=5)
    shown = notify(db, person, "Affichée", target="both", minutes_ago=2)
    for_eb = notify(db, person, "EB", target="eb", minutes_ago=3)
    theirs = notify(db, other, "Autre", minutes_ago=4)
    until = client.get(PATH, headers=auth_headers(person)).json()["items"][0]["createdAt"]
    newer = notify(db, person, "Arrivée entre-temps")
    response = client.post(f"{PATH}/read", json={"until": until}, headers=auth_headers(person))
    assert response.json() == {"updated": 2}
    assert read_at(db, old) and read_at(db, shown)
    assert read_at(db, newer) is None and read_at(db, for_eb) is None and read_at(db, theirs) is None


def test_un_invite_n_a_pas_la_cloche(client, db):
    guest = make_user(db, role="guest")
    invite(db, make_session(db, now_paris() + timedelta(days=3)), guest)
    notify(db, guest, "Pour l'invité")
    assert client.get(PATH, headers=auth_headers(guest)).status_code == 403
    assert client.get(PATH).status_code in (401, 403)


def test_l_em_ecrit_pour_le_bureau(db):
    person = make_user(db)
    session = TestSessionLocal()  # em_api when TEST_APP_DATABASE_URL is set
    try:
        row = notify_bureau(session, person.id, "commissions", "candidature", "Nouvelle candidature",
                            link_eb="/commissions/c1")
        session.commit()
        notification_id = row.id
    finally:
        session.close()
    saved = db.execute(
        text("select source_app, target_app, link, link_eb from public.notifications where id = :id"),
        {"id": notification_id},
    ).one()
    assert tuple(saved) == ("em", "eb", None, "/commissions/c1")


def test_l_em_refuse_un_lien_externe_pour_le_bureau(db):
    person = make_user(db)
    session = TestSessionLocal()
    try:
        try:
            notify_bureau(session, person.id, "commissions", "essai", "Titre", link_eb="https://exemple.test")
        except Exception as error:  # BadRequestException
            assert getattr(error, "status_code", None) == 400
        else:
            raise AssertionError("lien externe accepté")
    finally:
        session.rollback()
        session.close()
