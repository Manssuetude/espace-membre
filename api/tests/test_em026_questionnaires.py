"""EM-026: creating, closing and reading the results of a questionnaire are done in the Espace
Bureau. The EM keeps the member side: the list to answer, the answers, the history."""
import uuid

from app.models.questionnaire import Questionnaire
from tests.conftest import auth_headers, make_user


def test_the_admin_routes_are_gone(client, db):
    headers = auth_headers(make_user(db, role="admin"))
    questionnaire_id, user_id = uuid.uuid4(), uuid.uuid4()
    for method, path in [
        ("get", "/api/v1/questionnaires"),
        ("post", "/api/v1/questionnaires"),
        ("get", f"/api/v1/questionnaires/{questionnaire_id}"),
        ("patch", f"/api/v1/questionnaires/{questionnaire_id}"),
        ("delete", f"/api/v1/questionnaires/{questionnaire_id}"),
        ("get", f"/api/v1/questionnaires/{questionnaire_id}/responses"),
        ("get", f"/api/v1/questionnaires/{questionnaire_id}/responses/{user_id}"),
    ]:
        assert getattr(client, method)(path, headers=headers).status_code in (404, 405), path


def test_the_history_reads_the_title_from_the_member_route(client, db):
    """The member history page now reads the title with GET /{id}/me (the admin route answered 403)."""
    member = make_user(db)
    questionnaire = Questionnaire(id=uuid.uuid4(), title="Bilan de l'année", status="published")
    db.add(questionnaire)
    db.commit()
    headers = auth_headers(member)
    saved = client.post(f"/api/v1/questionnaires/{questionnaire.id}/me/answers",
                        json={"answers": [], "submit": False}, headers=headers)
    assert saved.status_code == 200, saved.text
    history = client.get("/api/v1/questionnaires/me/history", headers=headers).json()["data"]["data"]
    assert [item["questionnaireId"] for item in history] == [str(questionnaire.id)]
    detail = client.get(f"/api/v1/questionnaires/{questionnaire.id}/me", headers=headers).json()["data"]
    assert detail["title"] == "Bilan de l'année"
