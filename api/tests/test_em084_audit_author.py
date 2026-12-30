"""EM-084: the EM's writes reach bureau.audit_log with their author, the app "em" and
their reason.

The test database has no schema bureau (it belongs to the EB): this module creates
bureau.audit_log and the trigger bureau.audit_row() as the EB migration does
(supabase/migrations/202612231200_schemas_bureau_tresorerie.sql of Espace-Bureau,
§ 7.3), on public.users and public.commission_members, then drops them.
"""
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.audit_context import set_audit_actor, set_audit_reason
from app.models.user import User
from tests.conftest import TEST_APP_DATABASE_URL, TEST_DATABASE_URL, auth_headers, make_user, test_engine

AUDIT_SCHEMA = """
CREATE SCHEMA bureau;
CREATE TABLE bureau.audit_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT now(),
  actor_user_id uuid,
  app text CONSTRAINT audit_log_app_check CHECK (app IN ('em', 'eb', 'system')),
  action text NOT NULL CONSTRAINT audit_log_action_check CHECK (action IN ('insert', 'update', 'delete')),
  schema_name text NOT NULL,
  table_name text NOT NULL,
  row_id text,
  target_user_id uuid,
  before jsonb,
  after jsonb,
  reason text
);
CREATE FUNCTION bureau.audit_row()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_before jsonb;
  v_after jsonb;
  v_row jsonb;
  v_keys text[];
  v_row_id text;
  v_target text;
BEGIN
  IF tg_op IN ('UPDATE', 'DELETE') THEN
    v_before := to_jsonb(old) - 'password_hash';
  END IF;
  IF tg_op IN ('INSERT', 'UPDATE') THEN
    v_after := to_jsonb(new) - 'password_hash';
  END IF;
  IF tg_op = 'UPDATE' AND (v_before - 'updated_at') = (v_after - 'updated_at') THEN
    RETURN NULL;
  END IF;
  v_row := coalesce(v_after, v_before);
  v_keys := CASE WHEN tg_nargs = 0 THEN array['id'] ELSE tg_argv END;
  SELECT string_agg(v_row ->> k, ':' ORDER BY ord) INTO v_row_id
  FROM unnest(v_keys) WITH ORDINALITY AS u (k, ord);
  IF tg_table_schema = 'public' AND tg_table_name = 'users' THEN
    v_target := v_row ->> 'id';
  ELSE
    v_target := coalesce(v_row ->> 'user_id', v_row ->> 'guest_user_id');
  END IF;
  INSERT INTO bureau.audit_log (
    actor_user_id, app, action, schema_name, table_name, row_id, target_user_id, before, after, reason
  ) VALUES (
    nullif(current_setting('app.actor_user_id', true), '')::uuid,
    nullif(current_setting('app.name', true), ''),
    lower(tg_op), tg_table_schema, tg_table_name, v_row_id, v_target::uuid, v_before, v_after,
    nullif(btrim(current_setting('app.reason', true)), '')
  );
  RETURN NULL;
END
$$;
CREATE TRIGGER audit_row AFTER INSERT OR UPDATE OR DELETE ON public.users
  FOR EACH ROW EXECUTE FUNCTION bureau.audit_row();
CREATE TRIGGER audit_row AFTER INSERT OR UPDATE OR DELETE ON public.commission_members
  FOR EACH ROW EXECUTE FUNCTION bureau.audit_row();
"""


@pytest.fixture
def audit_log(db):
    """bureau.audit_log and its trigger, as the EB creates them; dropped after the test."""
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))
        connection.execute(text(AUDIT_SCHEMA))

    def rows(table="users", row_id=None):
        query = (
            "SELECT action, actor_user_id, app, reason, row_id FROM bureau.audit_log "
            "WHERE table_name = :table" + (" AND row_id = :row_id" if row_id else "") + " ORDER BY id"
        )
        with test_engine.connect() as connection:
            return connection.execute(text(query), {"table": table, "row_id": row_id}).all()

    yield rows
    db.close()  # its open transaction would block DROP TRIGGER
    with test_engine.begin() as connection:
        connection.execute(text("DROP TRIGGER IF EXISTS audit_row ON public.users"))
        connection.execute(text("DROP TRIGGER IF EXISTS audit_row ON public.commission_members"))
        connection.execute(text("DROP SCHEMA IF EXISTS bureau CASCADE"))


def test_profile_change_is_signed_by_the_member(client, db, audit_log):
    member = make_user(db, role="member")

    response = client.patch("/api/v1/users/me", json={"bio": "Lecteur de Montaigne"}, headers=auth_headers(member))
    assert response.status_code == 200, response.text

    updates = [r for r in audit_log(row_id=str(member.id)) if r.action == "update"]
    assert updates, "the profile change must reach the journal"
    assert all(r.actor_user_id == member.id and r.app == "em" for r in updates)


def test_two_members_in_a_row_are_not_mixed(client, db, audit_log):
    first = make_user(db, role="member")
    second = make_user(db, role="member")

    for member, bio in ((first, "Premier"), (second, "Second"), (first, "Premier encore")):
        response = client.patch("/api/v1/users/me", json={"bio": bio}, headers=auth_headers(member))
        assert response.status_code == 200, response.text

    for member in (first, second):
        updates = [r for r in audit_log(row_id=str(member.id)) if r.action == "update"]
        assert updates
        assert {r.actor_user_id for r in updates} == {member.id}


def test_write_without_user_has_no_author(db, audit_log):
    """A cron or an anonymous request: app em, no author, no reason."""
    user = make_user(db, role="member")  # make_user writes through a Session without actor
    db.query(User).filter(User.id == user.id).update({"bio": "Mise à jour sans auteur"})
    db.commit()

    rows = audit_log(row_id=str(user.id))
    assert [r.action for r in rows] == ["insert", "update"]
    assert all(r.actor_user_id is None and r.app == "em" and r.reason is None for r in rows)


def test_author_holds_after_a_commit_in_the_same_request(db, audit_log):
    actor = make_user(db, role="admin")
    target = make_user(db, role="member")
    set_audit_actor(db, actor.id)
    set_audit_reason(db, "Correction du nom (test)")

    for name in ("Toto", "Titi"):  # two transactions in the same Session
        db.query(User).filter(User.id == target.id).update({"first_name": name})
        db.commit()

    updates = [r for r in audit_log(row_id=str(target.id)) if r.action == "update"]
    assert len(updates) == 2
    assert all(r.actor_user_id == actor.id and r.reason == "Correction du nom (test)" for r in updates)


def test_login_is_signed_with_its_reason(db, audit_log):
    from app.services.auth_service import AuthService

    member = make_user(db, role="member", email="toto.durand@example.com")
    service = AuthService(db)
    code = service.otp_service.issue(member.email)

    assert service.verify_otp(member.email, code) is not None
    updates = [r for r in audit_log(row_id=str(member.id)) if r.action == "update"]
    assert [(r.actor_user_id, r.app, r.reason) for r in updates] == [(member.id, "em", "Connexion par code")]


def test_settings_never_leak_to_the_next_user_of_the_connection():
    """Like the transaction pooler: one physical connection, served to one request then
    another. set_config(..., true) ends with the transaction."""
    url = TEST_APP_DATABASE_URL or TEST_DATABASE_URL
    engine = create_engine(url, pool_size=1, max_overflow=0)
    Session = sessionmaker(bind=engine)
    try:
        first = Session()
        set_audit_actor(first, uuid.uuid4())
        set_audit_reason(first, "Raison de la première requête")
        assert first.execute(text("SELECT current_setting('app.actor_user_id', true)")).scalar()
        first.commit()
        first.close()

        # Same connection, outside any Session (no event): nothing left.
        with engine.connect() as raw:
            values = raw.execute(
                text("SELECT current_setting('app.actor_user_id', true), current_setting('app.reason', true), "
                     "current_setting('app.name', true)")
            ).one()
        assert all(value in (None, "") for value in values)

        second = Session()  # a later request without a user
        assert second.execute(text("SELECT current_setting('app.actor_user_id', true)")).scalar() == ""
        assert second.execute(text("SELECT current_setting('app.name', true)")).scalar() == "em"
        second.close()
    finally:
        engine.dispose()


def test_a_rolled_back_request_leaves_nothing(db):
    set_audit_actor(db, uuid.uuid4())
    db.rollback()
    db.info.clear()  # a new request starts with an empty Session
    assert db.execute(text("SELECT current_setting('app.actor_user_id', true)")).scalar() == ""
