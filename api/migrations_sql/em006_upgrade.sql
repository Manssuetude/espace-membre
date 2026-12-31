BEGIN;

-- Running upgrade c7d8e9f0a1b2 -> d8e9f0a1b2c3

ALTER TABLE public.users
            -- Everything hidden by default. Written with jsonb_build_object: in a
            -- JSON literal, the colon before false would be read as a bind parameter.
            ADD COLUMN directory_visibility jsonb NOT NULL DEFAULT jsonb_build_object(
                'phone', false, 'personal_email', false, 'city', false, 'birth_date', false,
                'job_title', false, 'links', false, 'cv_url', false),
            ADD COLUMN personal_email text,
            ADD COLUMN birth_date date,
            ADD COLUMN emergency_contact jsonb,
            ADD COLUMN job_title text,
            ADD COLUMN links jsonb DEFAULT '[]'::jsonb,
            ADD COLUMN cv_url text,
            ADD COLUMN what_i_do text,
            ADD COLUMN skills text[] DEFAULT '{}'::text[],
            ADD COLUMN needs text,
            ADD COLUMN announcements_seen_at timestamptz,
            -- admin and super_admin stay allowed while the v1 runs; the go-live
            -- script moves them to member and narrows this to ('guest','member').
            ADD CONSTRAINT ck_users_role
                CHECK (role IN ('guest','member','admin','super_admin')),
            ADD CONSTRAINT ck_users_status CHECK (status IN ('active','suspended'));

ALTER TABLE public.otps
            ADD COLUMN code_hash text,
            ADD COLUMN attempts integer NOT NULL DEFAULT 0,
            ADD COLUMN locked_until timestamptz,
            ADD CONSTRAINT ck_otps_attempts CHECK (attempts >= 0);

ALTER TABLE public.commissions
            ADD COLUMN kind text NOT NULL DEFAULT 'commission',
            ADD CONSTRAINT ck_commissions_kind CHECK (kind IN ('commission','bureau'));

CREATE UNIQUE INDEX uq_commissions_single_bureau ON public.commissions (kind) WHERE kind = 'bureau';

ALTER TABLE public.commission_members
            ADD COLUMN role text NOT NULL DEFAULT 'member',
            ADD COLUMN left_at timestamptz,
            ADD CONSTRAINT ck_commission_members_role
                CHECK (role IN ('leader','vice','member'));

DROP INDEX public.idx_commission_members_unique;

CREATE UNIQUE INDEX uq_commission_members_active ON public.commission_members (commission_id, user_id) WHERE left_at IS NULL;

CREATE UNIQUE INDEX uq_commission_members_active_role ON public.commission_members (commission_id, role) WHERE role IN ('leader','vice') AND left_at IS NULL;

ALTER TABLE public.session_registrations
            ADD COLUMN source text NOT NULL DEFAULT 'app',
            ADD CONSTRAINT ck_session_registrations_source CHECK (source IN ('app','on_site'));

ALTER TABLE public.session_invites
            ADD COLUMN origin text NOT NULL DEFAULT 'integration',
            ADD CONSTRAINT ck_session_invites_origin
                CHECK (origin IN ('member_request','integration','website_form'));

ALTER TABLE public.resources
            ADD COLUMN kind text NOT NULL DEFAULT 'session_resource',
            ADD CONSTRAINT ck_resources_kind CHECK (kind IN ('session_resource','minutes'));

ALTER TABLE public.feedbacks
            ADD COLUMN treatment_status text NOT NULL DEFAULT 'received',
            ADD COLUMN response text,
            ADD COLUMN responded_by uuid REFERENCES public.users (id),
            ADD COLUMN responded_at timestamptz,
            ADD CONSTRAINT ck_feedbacks_treatment_status
                CHECK (treatment_status IN ('received','in_progress','done'));

CREATE TABLE public.member_consents (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
            consent_type text NOT NULL
                CONSTRAINT ck_member_consents_type
                CHECK (consent_type IN ('image_rights','terms_privacy')),
            granted boolean NOT NULL,
            text_version text,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_member_consents_user_id ON public.member_consents (user_id);

        CREATE TABLE public.commission_permissions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            commission_id uuid NOT NULL REFERENCES public.commissions (id),
            capability text NOT NULL
                CONSTRAINT ck_commission_permissions_capability
                CHECK (capability IN ('publish_session_resources','publish_minutes')),
            granted_by uuid NOT NULL REFERENCES public.users (id),
            revoked_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_commission_permissions_commission_id
            ON public.commission_permissions (commission_id);

        CREATE TABLE public.attendance_windows (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id uuid NOT NULL REFERENCES public.sessions (id),
            secret text NOT NULL,
            rotation_seconds integer NOT NULL DEFAULT 15
                CONSTRAINT ck_attendance_windows_rotation CHECK (rotation_seconds > 0),
            opened_by uuid NOT NULL REFERENCES public.users (id),
            opened_at timestamptz NOT NULL DEFAULT now(),
            closes_at timestamptz,
            closed_at timestamptz
        );
        CREATE INDEX ix_attendance_windows_session_id ON public.attendance_windows (session_id);

        CREATE TABLE public.session_attendances (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id uuid NOT NULL REFERENCES public.sessions (id),
            user_id uuid NOT NULL REFERENCES public.users (id),
            method text NOT NULL
                CONSTRAINT ck_session_attendances_method
                CHECK (method IN ('qr','manual','on_site')),
            window_id uuid REFERENCES public.attendance_windows (id),
            recorded_by uuid REFERENCES public.users (id),
            recorded_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_session_attendances_session_user UNIQUE (session_id, user_id)
        );
        CREATE INDEX ix_session_attendances_user_id ON public.session_attendances (user_id);

        CREATE TABLE public.guest_decisions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            guest_user_id uuid NOT NULL REFERENCES public.users (id),
            decision text NOT NULL
                CONSTRAINT ck_guest_decisions_decision CHECK (decision IN ('accepted','refused')),
            reason text,
            decided_by uuid NOT NULL REFERENCES public.users (id),
            decided_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_guest_decisions_refusal_reason
                CHECK (decision <> 'refused' OR nullif(btrim(reason), '') IS NOT NULL)
        );
        CREATE INDEX ix_guest_decisions_guest_user_id ON public.guest_decisions (guest_user_id);

        CREATE TABLE public.guest_limit_exceptions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            guest_user_id uuid NOT NULL REFERENCES public.users (id),
            extra_invitations integer NOT NULL DEFAULT 1
                CONSTRAINT ck_guest_limit_exceptions_extra CHECK (extra_invitations > 0),
            reason text NOT NULL,
            granted_by uuid NOT NULL REFERENCES public.users (id),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_guest_limit_exceptions_guest_user_id
            ON public.guest_limit_exceptions (guest_user_id);

        CREATE TABLE public.resource_reads (
            resource_id uuid NOT NULL REFERENCES public.resources (id),
            reader_hash text NOT NULL,
            first_read_at date NOT NULL DEFAULT current_date,
            opens integer NOT NULL DEFAULT 1
                CONSTRAINT ck_resource_reads_opens CHECK (opens >= 1),
            PRIMARY KEY (resource_id, reader_hash)
        );

        CREATE TABLE public.events (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            title text NOT NULL,
            description text,
            kind text NOT NULL
                CONSTRAINT ck_events_kind CHECK (kind IN ('internal','external')),
            status text NOT NULL DEFAULT 'draft'
                CONSTRAINT ck_events_status
                CHECK (status IN ('draft','published','done','cancelled')),
            starts_at timestamptz NOT NULL,
            ends_at timestamptz,
            location_id uuid REFERENCES public.locations (id),
            location_text text,
            ticket_url text,
            photos_url text,
            max_participants integer
                CONSTRAINT ck_events_max_participants CHECK (max_participants > 0),
            organizer_commission_id uuid REFERENCES public.commissions (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            created_by uuid REFERENCES public.users (id) ON DELETE RESTRICT
        );
        CREATE INDEX ix_events_starts_at ON public.events (starts_at);

        CREATE TABLE public.event_registrations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            event_id uuid NOT NULL REFERENCES public.events (id),
            user_id uuid NOT NULL REFERENCES public.users (id),
            registered_at timestamptz NOT NULL DEFAULT now(),
            cancelled_at timestamptz
        );
        CREATE UNIQUE INDEX uq_event_registrations_active
            ON public.event_registrations (event_id, user_id) WHERE cancelled_at IS NULL;
        CREATE INDEX ix_event_registrations_user_id ON public.event_registrations (user_id);

        CREATE TABLE public.announcements (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            title text NOT NULL,
            body text NOT NULL,
            importance text NOT NULL DEFAULT 'normal'
                CONSTRAINT ck_announcements_importance
                CHECK (importance IN ('normal','important')),
            author_id uuid NOT NULL REFERENCES public.users (id),
            published_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );

        CREATE TABLE public.announcement_targets (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            announcement_id uuid NOT NULL
                REFERENCES public.announcements (id) ON DELETE CASCADE,
            target_type text NOT NULL
                CONSTRAINT ck_announcement_targets_type
                CHECK (target_type IN ('all','commission','taskforce','guests','late_dues')),
            -- Points to a commission or a taskforce depending on target_type: no FK.
            target_id uuid,
            CONSTRAINT ck_announcement_targets_target_id
                CHECK (target_type NOT IN ('commission','taskforce') OR target_id IS NOT NULL)
        );
        CREATE INDEX ix_announcement_targets_announcement_id
            ON public.announcement_targets (announcement_id);

        CREATE TABLE public.announcement_reads (
            announcement_id uuid NOT NULL REFERENCES public.announcements (id),
            reader_hash text NOT NULL,
            first_read_at date NOT NULL DEFAULT current_date,
            PRIMARY KEY (announcement_id, reader_hash)
        );;

CREATE TABLE public.notifications (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            recipient_id uuid NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
            domain text NOT NULL
                CONSTRAINT ck_notifications_domain CHECK (domain IN ('sessions','events','announcements','commissions','taskforces','dues','integration','library','system')),
            type text NOT NULL,
            title text NOT NULL,
            body text,
            link text,
            read_at timestamptz,
            email_status text NOT NULL DEFAULT 'none'
                CONSTRAINT ck_notifications_email_status
                CHECK (email_status IN ('none','queued','sent','deferred','failed')),
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_notifications_recipient_created
            ON public.notifications (recipient_id, created_at);

        CREATE TABLE public.notification_preferences (
            user_id uuid NOT NULL REFERENCES public.users (id),
            domain text NOT NULL
                CONSTRAINT ck_notification_preferences_domain
                CHECK (domain IN ('sessions','events','announcements','commissions','taskforces','dues','integration','library','system')),
            in_app boolean NOT NULL DEFAULT true,
            push boolean NOT NULL DEFAULT true,
            email boolean NOT NULL DEFAULT false,
            PRIMARY KEY (user_id, domain)
        );

        CREATE TABLE public.push_subscriptions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES public.users (id) ON DELETE CASCADE,
            app text NOT NULL CONSTRAINT ck_push_subscriptions_app CHECK (app IN ('em','eb')),
            endpoint text NOT NULL CONSTRAINT uq_push_subscriptions_endpoint UNIQUE,
            keys jsonb NOT NULL,
            last_used_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_push_subscriptions_user_id ON public.push_subscriptions (user_id);

        CREATE TABLE public.email_daily_counters (
            day date PRIMARY KEY,
            sent integer NOT NULL DEFAULT 0
                CONSTRAINT ck_email_daily_counters_sent CHECK (sent >= 0),
            received integer NOT NULL DEFAULT 0
                CONSTRAINT ck_email_daily_counters_received CHECK (received >= 0)
        );

        CREATE TABLE public.calendar_feeds (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES public.users (id),
            token_hash text NOT NULL CONSTRAINT uq_calendar_feeds_token_hash UNIQUE,
            include_sessions boolean NOT NULL DEFAULT true,
            include_events boolean NOT NULL DEFAULT true,
            include_commission boolean NOT NULL DEFAULT true,
            include_taskforce boolean NOT NULL DEFAULT true,
            revoked_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE UNIQUE INDEX uq_calendar_feeds_active_user
            ON public.calendar_feeds (user_id) WHERE revoked_at IS NULL;

        CREATE TABLE public.projects (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            name text NOT NULL,
            description text,
            status text NOT NULL DEFAULT 'proposed'
                CONSTRAINT ck_projects_status
                CHECK (status IN ('proposed','approved','preparing','in_progress',
                                  'paused','closed','archived')),
            lead_user_id uuid REFERENCES public.users (id),
            commission_id uuid REFERENCES public.commissions (id),
            drive_url text,
            closing_report text,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            created_by uuid REFERENCES public.users (id) ON DELETE RESTRICT,
            CONSTRAINT ck_projects_closing_report
                CHECK (status <> 'closed' OR nullif(btrim(closing_report), '') IS NOT NULL)
        );

        CREATE TABLE public.project_milestones (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            project_id uuid NOT NULL REFERENCES public.projects (id) ON DELETE CASCADE,
            title text NOT NULL,
            due_on date NOT NULL,
            done_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_project_milestones_project_id ON public.project_milestones (project_id);

        CREATE TABLE public.taskforces (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            project_id uuid NOT NULL REFERENCES public.projects (id),
            name text NOT NULL,
            description text,
            status text NOT NULL DEFAULT 'recruiting'
                CONSTRAINT ck_taskforces_status CHECK (status IN ('recruiting','active','closed')),
            lead_user_id uuid REFERENCES public.users (id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            created_by uuid REFERENCES public.users (id) ON DELETE RESTRICT
        );
        CREATE INDEX ix_taskforces_project_id ON public.taskforces (project_id);

        CREATE TABLE public.taskforce_members (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            taskforce_id uuid NOT NULL REFERENCES public.taskforces (id),
            user_id uuid NOT NULL REFERENCES public.users (id),
            joined_at timestamptz NOT NULL DEFAULT now(),
            left_at timestamptz
        );
        CREATE UNIQUE INDEX uq_taskforce_members_active
            ON public.taskforce_members (taskforce_id, user_id) WHERE left_at IS NULL;
        CREATE INDEX ix_taskforce_members_user_id ON public.taskforce_members (user_id);

        CREATE TABLE public.taskforce_tasks (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            taskforce_id uuid NOT NULL REFERENCES public.taskforces (id),
            title text NOT NULL,
            description text,
            owner_id uuid REFERENCES public.users (id),
            assignee_ids uuid[] NOT NULL DEFAULT '{}'::uuid[],
            priority text NOT NULL DEFAULT 'normal'
                CONSTRAINT ck_taskforce_tasks_priority CHECK (priority IN ('low','normal','high')),
            postponed_count integer NOT NULL DEFAULT 0
                CONSTRAINT ck_taskforce_tasks_postponed CHECK (postponed_count >= 0),
            status text NOT NULL DEFAULT 'todo'
                CONSTRAINT ck_taskforce_tasks_status
                CHECK (status IN ('todo','in_progress','in_validation','done')),
            starts_on date,
            due_on date,
            estimate_hours numeric(6,1)
                CONSTRAINT ck_taskforce_tasks_estimate CHECK (estimate_hours >= 0),
            validated_by uuid REFERENCES public.users (id),
            validated_at timestamptz,
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            created_by uuid REFERENCES public.users (id) ON DELETE RESTRICT,
            CONSTRAINT ck_taskforce_tasks_dates CHECK (due_on >= starts_on)
        );
        CREATE INDEX ix_taskforce_tasks_taskforce_id ON public.taskforce_tasks (taskforce_id);

        CREATE TABLE public.governance_documents (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            title text NOT NULL,
            doc_type text NOT NULL
                CONSTRAINT ck_governance_documents_type
                CHECK (doc_type IN ('bureau_minutes','ag_minutes')),
            doc_date date NOT NULL,
            drive_url text NOT NULL,
            published_by uuid NOT NULL REFERENCES public.users (id),
            created_at timestamptz NOT NULL DEFAULT now()
        );;

ALTER TABLE public.member_consents ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.commission_permissions ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.attendance_windows ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.session_attendances ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.guest_decisions ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.guest_limit_exceptions ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.resource_reads ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.events ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.event_registrations ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.announcements ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.announcement_targets ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.announcement_reads ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.notification_preferences ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.push_subscriptions ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.email_daily_counters ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.calendar_feeds ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.project_milestones ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.taskforces ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.taskforce_members ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.taskforce_tasks ENABLE ROW LEVEL SECURITY;

ALTER TABLE public.governance_documents ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION public.set_updated_at()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = ''
        AS $$
        BEGIN
            NEW.updated_at := now();
            RETURN NEW;
        END;
        $$;

CREATE TRIGGER trg_events_updated_at BEFORE UPDATE ON public.events FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_announcements_updated_at BEFORE UPDATE ON public.announcements FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_projects_updated_at BEFORE UPDATE ON public.projects FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_project_milestones_updated_at BEFORE UPDATE ON public.project_milestones FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_taskforces_updated_at BEFORE UPDATE ON public.taskforces FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_taskforce_tasks_updated_at BEFORE UPDATE ON public.taskforce_tasks FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE VIEW public.active_members WITH (security_invoker = true) AS
        SELECT u.id, u.email, u.first_name, u.last_name, u.avatar_url,
               u.member_since, u.created_at
        FROM public.users u
        WHERE u.role = 'member' AND u.status = 'active';

CREATE VIEW public.member_current_consents WITH (security_invoker = true) AS
        SELECT DISTINCT ON (c.user_id, c.consent_type)
               c.user_id, c.consent_type, c.granted, c.text_version,
               c.created_at AS decided_at
        FROM public.member_consents c
        ORDER BY c.user_id, c.consent_type, c.created_at DESC;

CREATE VIEW public.directory_members WITH (security_invoker = true) AS
        SELECT u.id, u.first_name, u.last_name, u.avatar_url, u.bio, u.member_since,
               u.what_i_do, u.skills, u.needs,
               COALESCE((
                   SELECT jsonb_agg(jsonb_build_object(
                              'id', c.id, 'name', c.name, 'kind', c.kind, 'role', cm.role)
                          ORDER BY c.name)
                   FROM public.commission_members cm
                   JOIN public.commissions c ON c.id = cm.commission_id
                   WHERE cm.user_id = u.id AND cm.left_at IS NULL AND c.status = 'active'
               ), '[]'::jsonb) AS commissions,
               CASE WHEN (u.directory_visibility ->> 'phone')::boolean THEN u.phone END AS phone,
               CASE WHEN (u.directory_visibility ->> 'personal_email')::boolean
                    THEN u.personal_email END AS personal_email,
               CASE WHEN (u.directory_visibility ->> 'city')::boolean THEN u.city END AS city,
               CASE WHEN (u.directory_visibility ->> 'birth_date')::boolean
                    THEN u.birth_date END AS birth_date,
               CASE WHEN (u.directory_visibility ->> 'job_title')::boolean
                    THEN u.job_title END AS job_title,
               CASE WHEN (u.directory_visibility ->> 'links')::boolean THEN u.links END AS links,
               CASE WHEN (u.directory_visibility ->> 'cv_url')::boolean THEN u.cv_url END AS cv_url
        FROM public.users u
        WHERE u.role = 'member' AND u.status = 'active';

CREATE VIEW public.guest_invitation_counts WITH (security_invoker = true) AS
        SELECT g.id AS guest_user_id,
               g.received,
               3 + g.extra AS invitation_limit,
               GREATEST(3 + g.extra - g.received, 0) AS remaining
        FROM (
            SELECT u.id,
                   (SELECT count(*) FROM public.session_invites si
                    WHERE lower(si.email) = lower(u.email)
                      AND si.status <> 'cancelled')::integer AS received,
                   (SELECT COALESCE(sum(e.extra_invitations), 0) FROM public.guest_limit_exceptions e
                    WHERE e.guest_user_id = u.id)::integer AS extra
            FROM public.users u
            WHERE u.role = 'guest'
        ) g;

UPDATE alembic_version SET version_num='d8e9f0a1b2c3' WHERE alembic_version.version_num = 'c7d8e9f0a1b2';

COMMIT;

