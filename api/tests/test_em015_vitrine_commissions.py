"""EM-015: the page of a commission shows its showcase (EB-024), read from
bureau.v_vitrines_commissions and bureau.v_objectifs_commissions.

The test database has no schema bureau (it belongs to the EB): the fixture `views` creates
the two tables and the two views as the EB migration does
(supabase/migrations/202612312000_vitrine_commissions.sql of Espace-Bureau), with SELECT on the
views only for em_api, then drops them.
"""
import json
import uuid
from datetime import datetime

import pytest
from sqlalchemy import text

from app.models.commission import Commission
from tests.conftest import auth_headers, make_user, test_engine

SCHEMA = """
CREATE SCHEMA bureau;
CREATE TABLE bureau.commission_showcases (
  commission_id uuid PRIMARY KEY REFERENCES public.commissions (id) ON DELETE CASCADE,
  activities text CHECK (btrim(activities) <> ''),
  media jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(media) = 'array')
);
CREATE TABLE bureau.commission_objectives (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  commission_id uuid NOT NULL REFERENCES public.commissions (id) ON DELETE CASCADE,
  year integer NOT NULL,
  title text NOT NULL,
  status text NOT NULL DEFAULT 'open',
  review text
);
CREATE VIEW bureau.v_vitrines_commissions WITH (security_invoker = false) AS
SELECT s.commission_id, s.activities, s.media
FROM bureau.commission_showcases s
JOIN public.commissions c ON c.id = s.commission_id
WHERE c.status = 'active';
CREATE VIEW bureau.v_objectifs_commissions WITH (security_invoker = false) AS
SELECT o.id, o.commission_id, o.year, o.title, o.status
FROM bureau.commission_objectives o
JOIN public.commissions c ON c.id = o.commission_id
WHERE c.status = 'active';
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'em_api') THEN
    GRANT USAGE ON SCHEMA bureau TO em_api;
    GRANT SELECT ON bureau.v_vitrines_commissions, bureau.v_objectifs_commissions TO em_api;
  END IF;
END
$$;
"""

ACTIVITIES = "Nous préparons l'accueil des nouveaux membres et les soirées de rentrée."
MEDIA = [
    {"title": "Photos de la rentrée", "url": "https://drive.google.com/drive/folders/fictif-1"},
    {"title": "", "url": "https://drive.google.com/file/d/fictif-2"},
    {"title": "Lien cassé"},
]


@pytest.fixture
def views(db):
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))
        connection.execute(text(SCHEMA))
    yield
    db.close()
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))


def make_commission(db, status="active"):
    commission = Commission(
        id=uuid.uuid4(), name="Intégration", description="Présentation de la commission.",
        status=status, created_at=datetime.utcnow(), updated_at=datetime.utcnow(),
    )
    db.add(commission)
    db.commit()
    return commission


def write_showcase(commission, activities=ACTIVITIES, media=MEDIA, objectives=()):
    """Written the way the EB does, by the schema owner: em_api has no right on the tables."""
    with test_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO bureau.commission_showcases (commission_id, activities, media) "
                 "VALUES (:id, :activities, CAST(:media AS jsonb))"),
            {"id": commission.id, "activities": activities, "media": json.dumps(media)},
        )
        for year, title, status in objectives:
            connection.execute(
                text("INSERT INTO bureau.commission_objectives (commission_id, year, title, status, review) "
                     "VALUES (:id, :year, :title, :status, 'Bilan interne du Bureau')"),
                {"id": commission.id, "year": year, "title": title, "status": status},
            )


def showcase_of(client, db, commission):
    member = make_user(db)
    response = client.get(f"/api/v1/commissions/{commission.id}", headers=auth_headers(member))
    assert response.status_code == 200
    return response.json()["data"]["showcase"]


def test_the_page_shows_activities_media_and_objectives(client, db, views):
    commission = make_commission(db)
    write_showcase(commission, objectives=[(2026, "Accueillir vingt invités", "reached"),
                                           (2027, "Organiser deux soirées", "open")])
    showcase = showcase_of(client, db, commission)
    assert showcase["activities"] == ACTIVITIES
    assert showcase["media"] == [
        {"title": "Photos de la rentrée", "url": "https://drive.google.com/drive/folders/fictif-1"},
        {"title": "https://drive.google.com/file/d/fictif-2", "url": "https://drive.google.com/file/d/fictif-2"},
    ]
    assert [(o["year"], o["title"], o["status"]) for o in showcase["objectives"]] == [
        (2027, "Organiser deux soirées", "open"),
        (2026, "Accueillir vingt invités", "reached"),
    ]
    assert "review" not in showcase["objectives"][0]


def test_a_commission_without_showcase_has_an_empty_one(client, db, views):
    assert showcase_of(client, db, make_commission(db)) == {"activities": None, "media": [], "objectives": []}


def test_an_archived_commission_shows_no_showcase(client, db, views):
    commission = make_commission(db, status="archived")
    write_showcase(commission, objectives=[(2026, "Objectif", "open")])
    assert showcase_of(client, db, commission) == {"activities": None, "media": [], "objectives": []}


def test_without_the_views_the_page_still_works(client, db):
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))
    assert showcase_of(client, db, make_commission(db)) == {"activities": None, "media": [], "objectives": []}
