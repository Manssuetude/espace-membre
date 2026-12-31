"""Decision of 31/12: a questionnaire is anonymous or with the names, as its creator (EB)
chooses (public.questionnaires.is_anonymous). The member sees it before answering."""
import uuid

from sqlalchemy import text

from app.models.questionnaire import Questionnaire
from tests.conftest import auth_headers, make_user


def make_questionnaire(db, **fields):
    questionnaire = Questionnaire(id=uuid.uuid4(), title="Questionnaire de test", status="published", **fields)
    db.add(questionnaire)
    db.commit()
    return questionnaire


def test_a_questionnaire_is_anonymous_by_default(client, db):
    member = make_user(db)
    questionnaire = make_questionnaire(db)
    response = client.get(f"/api/v1/questionnaires/{questionnaire.id}/me", headers=auth_headers(member))
    assert response.status_code == 200
    assert response.json()["data"]["isAnonymous"] is True


def test_the_member_sees_a_questionnaire_with_the_names(client, db):
    member = make_user(db)
    questionnaire = make_questionnaire(db, is_anonymous=False)
    headers = auth_headers(member)

    detail = client.get(f"/api/v1/questionnaires/{questionnaire.id}/me", headers=headers).json()["data"]
    assert detail["isAnonymous"] is False

    unanswered = client.get("/api/v1/questionnaires/me/unanswered", headers=headers).json()["data"]["data"]
    assert [item["isAnonymous"] for item in unanswered if item["id"] == str(questionnaire.id)] == [False]


def test_a_row_written_without_the_column_is_anonymous(db):
    """What the migration does for the existing questionnaires: server default true."""
    questionnaire_id = uuid.uuid4()
    db.execute(
        text(
            "INSERT INTO questionnaires (id, title, status, created_at, updated_at) "
            "VALUES (:id, 'Ancien questionnaire', 'published', now(), now())"
        ),
        {"id": questionnaire_id},
    )
    value = db.execute(text("SELECT is_anonymous FROM questionnaires WHERE id = :id"), {"id": questionnaire_id}).scalar()
    assert value is True
