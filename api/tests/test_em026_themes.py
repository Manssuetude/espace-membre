"""EM-026: the windows, the decisions on the themes and the theme votes are run in the Espace
Bureau. The EM keeps the member side: the window status, the proposals and the list of themes."""
import uuid
from datetime import datetime, timedelta

from app.models.theme import Theme, ThemeProposalWindow
from tests.conftest import auth_headers, make_user


def test_the_admin_routes_are_gone(client, db):
    headers = auth_headers(make_user(db, role="admin"))
    theme_id = uuid.uuid4()
    for method, path in [
        ("post", "/api/v1/themes/window/open"),
        ("patch", f"/api/v1/themes/window/{theme_id}/extend"),
        ("post", f"/api/v1/themes/window/{theme_id}/close"),
        ("post", "/api/v1/themes/admin/create"),
        ("patch", f"/api/v1/themes/{theme_id}"),
        ("delete", f"/api/v1/themes/{theme_id}"),
        ("post", "/api/v1/themes/window/create-poll"),
    ]:
        assert getattr(client, method)(path, headers=headers).status_code in (404, 405), path


def test_a_member_still_proposes_a_theme_in_an_open_window(client, db):
    admin = make_user(db, role="admin")
    window = ThemeProposalWindow(start_date=datetime.utcnow() - timedelta(days=1),
                                 end_date=datetime.utcnow() + timedelta(days=5), is_active=True, created_by=admin.id)
    db.add(window)
    db.commit()
    member = make_user(db)
    headers = auth_headers(member)
    assert client.get("/api/v1/themes/window/status", headers=headers).json()["data"]["isOpen"] is True
    response = client.post("/api/v1/themes", json={"title": "La patience", "description": "Un thème"}, headers=headers)
    assert response.status_code == 200, response.text
    theme = db.query(Theme).filter(Theme.submitted_by == member.id).one()
    assert (theme.status, theme.window_id) == ("pending", window.id)
