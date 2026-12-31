"""EM-026: the organization of the Awards is in the Espace Bureau. The EM keeps the member side
(proposals, vote, palmarès, trophies) and no longer creates nor changes award_settings."""
from app.models.award import AwardSettings
from tests.conftest import auth_headers, make_award_manager_commission_member, make_user


def test_reading_the_settings_creates_no_row(client, db):
    db.query(AwardSettings).delete()
    db.commit()
    response = client.get("/api/v1/awards/settings", headers=auth_headers(make_user(db)))
    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["teasingStartAt"], data["nominationStartAt"], data["voteStartAt"], data["emailMode"]) == (
        None, None, None, "off")
    assert client.get("/api/v1/awards/categories", headers=auth_headers(make_user(db))).json()["data"] == []
    assert db.query(AwardSettings).count() == 0


def test_the_organization_routes_are_gone(client, db):
    manager = make_award_manager_commission_member(db)
    headers = auth_headers(manager)
    for method, path in [
        ("post", "/api/v1/awards/categories"),
        ("patch", "/api/v1/awards/settings"),
        ("post", "/api/v1/awards/close-all-nominations"),
        ("post", "/api/v1/awards/publish-all-results"),
        ("get", "/api/v1/awards/ceremony/preparation"),
        ("get", "/api/v1/awards/participation"),
        ("post", "/api/v1/awards/reset-all"),
        ("get", "/api/v1/awards/am-i-award-manager"),
    ]:
        assert getattr(client, method)(path, headers=headers).status_code in (404, 405), path
