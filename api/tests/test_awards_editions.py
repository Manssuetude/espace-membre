"""Awards: one edition per year (public.award_categories.edition_year).

The members nominate and vote only on the prizes of the edition in progress (same year as
award_settings.edition_year); the palmarès and the trophies keep every edition, with its year.
"""
from datetime import datetime, timedelta

from app.models.award import AwardCategory, AwardWinner
from app.models.user_award import UserAwardWin
from app.services.award_service import AwardService
from tests.conftest import auth_headers, make_award_manager_commission_member, make_user
from tests.test_awards import get_settings, make_candidate, make_category


def open_nominations(db):
    settings = get_settings(db)
    settings.edition_year = 2027
    settings.teasing_start_at = None
    settings.nomination_start_at = datetime.utcnow() - timedelta(days=1)
    settings.nomination_end_at = datetime.utcnow() + timedelta(days=5)
    db.commit()
    return settings


def past_prize(db, name="Prix 2026", published=True):
    """A prize of the 2026 edition, published with one winner."""
    category = make_category(db, name=name, edition_year=2026, nominations_open=False)
    winner = make_user(db)
    candidate = make_candidate(db, category, winner, votes=3)
    db.add(AwardWinner(category_id=category.id, candidate_id=candidate.id))
    if published:
        category.results_published_at = datetime.utcnow() - timedelta(days=200)
    db.commit()
    return category, winner


def test_the_member_only_sees_the_prizes_of_the_edition_in_progress(client, db):
    open_nominations(db)
    current = make_category(db, name="Prix 2027")
    past, _ = past_prize(db)
    response = client.get("/api/v1/awards/categories", headers=auth_headers(make_user(db)))
    assert response.status_code == 200
    listed = {c["id"]: c["editionYear"] for c in response.json()["data"]}
    assert listed == {str(current.id): 2027}
    assert str(past.id) not in listed
    assert client.get(f"/api/v1/awards/categories/{past.id}", headers=auth_headers(make_user(db))).status_code == 404


def test_no_nomination_nor_vote_on_a_past_edition(client, db):
    open_nominations(db)
    past, _ = past_prize(db, published=False)
    member, nominee = make_user(db), make_user(db)
    headers = auth_headers(member)
    response = client.post(
        f"/api/v1/awards/categories/{past.id}/nominations", json={"nominatedUserId": str(nominee.id)}, headers=headers
    )
    assert response.status_code == 404
    candidate = make_candidate(db, past, nominee)
    response = client.post(f"/api/v1/awards/categories/{past.id}/vote", json={"candidateId": str(candidate.id)}, headers=headers)
    assert response.status_code == 404


def test_the_palmares_keeps_every_edition_with_its_year(client, db):
    open_nominations(db)
    old, winner = past_prize(db, name="Prix d'hier")
    make_category(db, name="Prix 2027 pas encore publié")
    recent = make_category(db, name="Prix 2027 publié", nominations_open=False)
    recent_winner = make_user(db)
    candidate = make_candidate(db, recent, recent_winner)
    db.add(AwardWinner(category_id=recent.id, candidate_id=candidate.id))
    recent.results_published_at = datetime.utcnow()
    db.commit()

    response = client.get("/api/v1/awards/palmares", headers=auth_headers(make_user(db)))
    assert response.status_code == 200
    items = response.json()["data"]
    assert [(i["name"], i["editionYear"]) for i in items] == [("Prix 2027 publié", 2027), ("Prix d'hier", 2026)]
    assert items[1]["winners"][0]["name"] == f"{winner.first_name} {winner.last_name}"
    assert "votes" not in items[1]["winners"][0]


def test_the_trophies_keep_every_edition(client, db):
    member = make_user(db)
    for year in (2026, 2027):
        db.add(UserAwardWin(user_id=member.id, award_name=f"Prix {year}", year=year))
    db.commit()
    response = client.get("/api/v1/award-wins/me", headers=auth_headers(member))
    assert response.status_code == 200
    assert sorted(w["year"] for w in response.json()["data"]) == [2026, 2027]


def test_a_new_prize_belongs_to_the_edition_of_the_settings(client, db):
    open_nominations(db)
    manager = make_award_manager_commission_member(db)
    response = client.post(
        "/api/v1/awards/categories",
        json={"name": "Nouveau prix", "targetType": "member", "orderIndex": 0},
        headers=auth_headers(manager),
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["editionYear"] == 2027
    assert db.query(AwardCategory).filter_by(name="Nouveau prix").one().edition_year == 2027


def test_reset_keeps_the_past_editions(client, db):
    open_nominations(db)
    past, winner = past_prize(db)
    db.add(UserAwardWin(user_id=winner.id, award_name=past.name, year=2026))
    db.commit()
    AwardService(db).reset_all()
    db.expire_all()
    assert db.query(AwardWinner).filter_by(category_id=past.id).count() == 1
    assert db.query(AwardCategory).filter_by(id=past.id).one().results_published_at is not None
    assert db.query(UserAwardWin).filter_by(user_id=winner.id, year=2026).count() == 1
