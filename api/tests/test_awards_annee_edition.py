"""Since EB-036 the edition changes in the Espace Bureau only: the v1 admin of the EM can no
longer change award_settings.edition_year (400, nothing written)."""
from datetime import datetime, timedelta

from tests.conftest import auth_headers, make_award_manager_commission_member
from tests.test_awards import get_settings


def test_a_patch_that_changes_the_year_is_refused_and_changes_nothing(client, db):
    settings = get_settings(db)
    settings.edition_year = 2026
    settings.vote_start_at = None
    db.commit()
    manager = make_award_manager_commission_member(db)
    later = (datetime.utcnow() + timedelta(days=30)).isoformat()

    response = client.patch(
        "/api/v1/awards/settings", json={"editionYear": 2027, "voteStartAt": later}, headers=auth_headers(manager)
    )
    assert response.status_code == 400
    assert "Espace Bureau" in response.json()["detail"]
    db.expire_all()
    settings = get_settings(db)
    assert settings.edition_year == 2026
    assert settings.vote_start_at is None


def test_the_same_year_is_accepted(client, db):
    settings = get_settings(db)
    settings.edition_year = 2026
    db.commit()
    manager = make_award_manager_commission_member(db)
    response = client.patch("/api/v1/awards/settings", json={"editionYear": 2026}, headers=auth_headers(manager))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["editionYear"] == 2026
