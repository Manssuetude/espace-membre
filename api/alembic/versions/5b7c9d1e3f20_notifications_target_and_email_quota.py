"""notifications: target and source app, e-mail priority; shared daily and monthly e-mail quota

Revision ID: 5b7c9d1e3f20
Revises: 8d2f4b6a1e93
Create Date: 2026-12-31 18:00:00.000000

COM-013 (common service of notifications, plan of the Espace Bureau, COM-013 and COM-014),
first PR. Documented in docs/schema-workspace/ (same PR).

1. public.notifications gains:
   - target_app (em, eb, both; default em): the app where the notification is shown;
   - source_app (em, eb; default eb): the app that wrote it;
   - link_eb: link in the EB, when the notification is shown there (link stays the EM one);
   - email_priority (2 to 4, empty when no mail is sent): order of the mails under the quota;
   - email_expires_at: past this moment, a mail that could not leave is not sent any more.
2. The domains polls and awards join the allowed list, in notifications and in
   notification_preferences (same list).
3. public.reserve_emails(count, priority) books places in public.email_daily_counters (one row
   per UTC day, the day of the Resend quota), under a row lock, and answers how many mails may
   leave; public.release_emails(count, day) gives places back (a mail that failed). Executable
   by em_api and eb_api, which already have SELECT, INSERT, UPDATE on the table: the
   functions run with the rights of the caller (SECURITY INVOKER).

Quota (Resend free plan, decision 0010 of the EB; ceilings validated by Wilfried on 31/12/2026),
received mails included. Each priority may fill the UTC day and the UTC month (sum of sent +
received since the 1st of the month) up to its ceilings, so the higher ones keep room:

    priority                      day    month
    1 (login codes, never in      100    3 000
       notifications)
    2                              80    2 800
    3                              65    2 600
    4                              50    2 400

reserve_emails grants the smallest of the asked count, the room left in the day and the room
left in the month. Every call locks the row of the day, so two calls never overbook.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "5b7c9d1e3f20"
down_revision: Union[str, None] = "8d2f4b6a1e93"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD_DOMAINS = (
    "'sessions','events','announcements','commissions','taskforces',"
    "'dues','integration','library','system'"
)
NEW_DOMAINS = OLD_DOMAINS + ",'polls','awards'"

# Shared with the tests (create_all makes no function).
FUNCTIONS_SQL = """
CREATE OR REPLACE FUNCTION public.reserve_emails(p_count integer, p_priority integer)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_day date := (now() AT TIME ZONE 'UTC')::date;
    v_ceiling integer;
    v_month_ceiling integer;
    v_used integer;
    v_month_used integer;
    v_granted integer;
BEGIN
    IF p_count IS NULL OR p_count < 0 THEN
        RAISE EXCEPTION 'reserve_emails: count must be 0 or more (here %)', p_count;
    END IF;
    v_ceiling := CASE p_priority WHEN 1 THEN 100 WHEN 2 THEN 80 WHEN 3 THEN 65 WHEN 4 THEN 50 END;
    v_month_ceiling := CASE p_priority WHEN 1 THEN 3000 WHEN 2 THEN 2800 WHEN 3 THEN 2600 WHEN 4 THEN 2400 END;
    IF v_ceiling IS NULL THEN
        RAISE EXCEPTION 'reserve_emails: priority must be 1 to 4 (here %)', p_priority;
    END IF;
    INSERT INTO public.email_daily_counters (day) VALUES (v_day) ON CONFLICT (day) DO NOTHING;
    SELECT sent + received INTO v_used FROM public.email_daily_counters WHERE day = v_day FOR UPDATE;
    SELECT COALESCE(SUM(sent + received), 0) INTO v_month_used FROM public.email_daily_counters
        WHERE day >= date_trunc('month', v_day)::date AND day <= v_day;
    v_granted := LEAST(p_count, GREATEST(v_ceiling - v_used, 0), GREATEST(v_month_ceiling - v_month_used, 0));
    IF v_granted > 0 THEN
        UPDATE public.email_daily_counters SET sent = sent + v_granted WHERE day = v_day;
    END IF;
    RETURN v_granted;
END
$$;

CREATE OR REPLACE FUNCTION public.release_emails(
    p_count integer, p_day date DEFAULT (now() AT TIME ZONE 'UTC')::date
)
RETURNS void
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF p_count IS NULL OR p_count < 0 THEN
        RAISE EXCEPTION 'release_emails: count must be 0 or more (here %)', p_count;
    END IF;
    UPDATE public.email_daily_counters SET sent = GREATEST(sent - p_count, 0) WHERE day = p_day;
END
$$;

REVOKE ALL ON FUNCTION public.reserve_emails(integer, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.release_emails(integer, date) FROM PUBLIC;
DO $$
DECLARE r text;
BEGIN
    FOREACH r IN ARRAY ARRAY['em_api', 'eb_api'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('GRANT EXECUTE ON FUNCTION public.reserve_emails(integer, integer) TO %I', r);
            EXECUTE format('GRANT EXECUTE ON FUNCTION public.release_emails(integer, date) TO %I', r);
        END IF;
    END LOOP;
END
$$;
"""


def _domains(domains: str) -> None:
    for table, name in (
        ("notifications", "ck_notifications_domain"),
        ("notification_preferences", "ck_notification_preferences_domain"),
    ):
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"domain IN ({domains})")


def upgrade() -> None:
    op.add_column("notifications", sa.Column("target_app", sa.Text(), server_default=sa.text("'em'"), nullable=False))
    op.add_column("notifications", sa.Column("source_app", sa.Text(), server_default=sa.text("'eb'"), nullable=False))
    op.add_column("notifications", sa.Column("link_eb", sa.Text(), nullable=True))
    op.add_column("notifications", sa.Column("email_priority", sa.SmallInteger(), nullable=True))
    op.add_column("notifications", sa.Column("email_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("ck_notifications_target_app", "notifications", "target_app IN ('em','eb','both')")
    op.create_check_constraint("ck_notifications_source_app", "notifications", "source_app IN ('em','eb')")
    op.create_check_constraint(
        "ck_notifications_email_priority", "notifications", "email_priority BETWEEN 2 AND 4"
    )
    _domains(NEW_DOMAINS)
    op.execute(FUNCTIONS_SQL)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS public.release_emails(integer, date)")
    op.execute("DROP FUNCTION IF EXISTS public.reserve_emails(integer, integer)")
    # Fails if a row uses polls or awards: delete or move them first.
    _domains(OLD_DOMAINS)
    op.drop_constraint("ck_notifications_email_priority", "notifications", type_="check")
    op.drop_constraint("ck_notifications_source_app", "notifications", type_="check")
    op.drop_constraint("ck_notifications_target_app", "notifications", type_="check")
    for column in ("email_expires_at", "email_priority", "link_eb", "source_app", "target_app"):
        op.drop_column("notifications", column)
