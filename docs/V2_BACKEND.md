# Espace Membre v2: backend changes

What the v2 work added to `manssu_backend-main`, by feature, with the rules each one enforces. The
product source is the technical specification v1.3 (CDC) and the development backlog (EM-xxx ids).
The frontend is out of scope here: every item below is an API.

## Running it locally

```bash
docker run -d --name manssu-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=manssu_local -p 55433:5432 postgres:16
docker exec manssu-pg psql -U postgres -c "CREATE DATABASE manssu_test"

cd manssu_backend-main
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt   # bin/ instead of Scripts/ on macOS and Linux
# .env: ENVIRONMENT=development, LOCAL_DB_PORT=55433, LOCAL_DB_PASSWORD=postgres, a random SECRET_KEY
alembic upgrade head
TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55433/manssu_test pytest -q
```

No real key is needed: the suite records every mail instead of sending it (`sent_emails` fixture),
fakes R2, and uses its own database. `tests/test_migrations.py` fails when two migrations share a
revision or split the history in several heads.

## Conventions

- Layers stay as in `CLAUDE.md`: route, dependency, schema, service, model. New logic lives in services.
- A service that changes data and must leave a trace calls `AuditService.record` **before** its own
  `commit`, so the action and its trace are one transaction.
- Anything sent to many people goes through `app/services/bulk_email.py` (background task, one failing
  recipient never stops the others). Single notifications use `ResendEmailService.send_notification_email`
  (text is HTML escaped) or `send_template_email` (editable mails).
- Anything that must happen on a date is a **scheduled job** (below), idempotent by construction.
- Access by commission goes through `app/core/permissions.py` (`admin_or_commission(...)`,
  `commission_people(...)`). Commissions are matched on their name, ignoring case and accents.

## Security and platform (EM-006 to EM-011)

| What | Where |
|---|---|
| OTP stored as keyed hash, 5 wrong tries burn the code, 60 s between two codes (429) | `auth_service.py`, `core/security.py` |
| Resource edits limited to the author or an admin | `resource_service.py` |
| Request and response logs mask tokens, codes, phone, address; non JSON bodies are not logged | `core/log_redaction.py`, `main.py` |
| HTTP security headers on every response, CORS limited to the headers the frontend uses | `core/security_headers.py`, `main.py` |
| Real logout: each JWT has a `jti`, logging out stores it in `revoked_tokens` | `token_service.py` |
| Members list for non admins carries no phone or address | `user_service.py` |
| `Server-Timing` header and slow request warning (over 1.5 s) | `main.py` |
| Audit trail: who did what to whom, before and after, readable by admins at `GET /api/v1/audit-log` | `audit_service.py` |

Existing sessions issued before the logout change have no `jti`: they cannot be revoked and expire on
their own (7 days at most).

## Scheduled jobs (EM-010)

`GET|POST /api/v1/cron/tick` runs every job registered with `@cron_job` in `services/scheduled_jobs.py`,
protected by `CRON_SECRET` (closed when unset). It answers 500 when a job failed so Vercel shows it,
and `?job=name` runs a single job by hand. `vercel.json` calls it daily at 08:30 UTC.

On the Vercel Hobby plan a cron runs once a day, up to 59 minutes late, so jobs work on "what is due now"
and keep a marker so they never act twice.

| Job | What it does | Marker |
|---|---|---|
| `absence_alerts` | Alert after 3 consecutive absences, with a follow-up field | one alert per streak |
| `expire_invites` | Invitation links unused after 7 days become `expired` | status |
| `guest_limit_alerts` | Mails the Integration team at 2 and 3 attended séances of a guest | `guest_limit_alerts` |
| `media_consent_digest` | Day before a séance: photo and video refusals to Communication Digitale | `sessions.media_digest_sent_at` |
| `birthday_mails` | Birthday mail on the day, Paris time, 29 February on the 28th in common years | `users.last_birthday_mail_year` |

## Members, presence, integration (lots 1 and 2)

| Endpoint | Who | Notes |
|---|---|---|
| `GET /members`, `GET /members/export` | admins, Secretariat, Bureau, Integration | Sorted, filtered, paginated, commission badges, counters. Excel cells are always text (no formula injection). Guests and deleted accounts never listed |
| `POST /members/{id}/suspend`, `/reactivate`, `/remove` | admins, Secretariat, Integration | `remove` sets status `left` (locked, history kept). Admin accounts need a super admin. Traced |
| `POST /attendance/sessions/{id}/scan-session`, `.../close`, `GET` | admins, Secretariat | New code at every opening, closes by itself after 1 h (checked at each scan) |
| `POST /attendance/scan` | any logged in person | Members, and guests invited to that séance. Scanning twice is harmless |
| `POST/GET /attendance/sessions/{id}/records` | admins, Secretariat | Bulk entry and a posteriori correction, only real changes are written and traced |
| `GET/PATCH /attendance/absence-alerts` | admins, Secretariat | Follow-up: who contacted the person, when, note |
| `GET /integration/guests` | admins, Integration | Séances, attended count against the limit of 3, sponsor mini profile, decision |
| `POST /integration/guests/{id}/validate`, `/refuse` | admins, Integration | Validate promotes to member. Both are traced |
| `POST /integration/members/{id}/confirm` | admins, Secretariat, Integration | Sends welcome mail 2, once |
| `GET/PUT/DELETE /email-templates/{key}`, `/preview`, `/attachments` | admins | Welcome mails 1 and 2, text and attachments (R2, 5 files of 5 MB, PDF, images, text documents) |

Presence has one write path (`AttendanceService._write_presence`): QR scans, bulk entry and the older
`POST /sessions/{id}/attendance/{user_id}` all keep the dated history, the registration and the séance
attendance rate in agreement.

Guest access ends at **23:00 Paris time on the day of the séance** (never in the middle of a séance that runs
later), whether or not they were validated that day. The reachable surface of a guest is pinned by
`tests/test_guest_scope.py`.

Validation: the guest becomes a member, welcome mail 1 goes to the person and a notice goes to whoever must
confirm (Secretariat, and the leaders of Integration). Confirming sends mail 2.

## Profile, directory, privacy (lot 3)

- Profile: date of birth, emergency contact, job, social links, skills, photo and video refusals.
  Visibility is chosen field by field (`private`, `bureau`, `members`); the emergency contact is only for the
  person, the Bureau and admins. Rules in `core/profile.py`, cards in `directory_service.py`.
- `GET /directory`, `GET /directory/{id}`: one card per active member, each field shown only if its owner opened
  it to the reader. `GET /directory/skills`: search by commission leaders and admins.
- **Obligations gate**: until the required profile fields are filled and the required forms accepted
  (`core/required_forms.py`, currently image rights), every route answers 403 `OBLIGATIONS_PENDING` except
  login and logout, the person's own profile, `/obligations`, and the data rights. Add a form by adding an
  entry; raise its version to ask everyone again. `OBLIGATIONS_GATE_ENABLED=false` lifts the gate.
  **At release every existing member is blocked until they complete their profile.**
- `POST /users/me/avatar`: PNG, JPEG or WebP checked on their content, 2 MB, stored in R2 (needs
  `R2_PUBLIC_BASE_URL`).
- `GET /users/me/export`: everything held about the person as JSON. `POST /users/me/delete` anonymizes the
  account (erases identity, copies of the email, audit labels, stored photo; locks it; keeps the participation
  history). The last super admin cannot delete themselves.
  `tests/test_privacy_rights.py` fails when a new foreign key to `users` is not classified in
  `privacy_service.py`, so a new table cannot silently escape the export.

## Communication, pilotage and pages (lots 5 and 6)

- **Notification center** (`/api/v1/notifications`): in-app history (read or unread) and one email choice per
  member and per type (`core/notification_types.py`). Account and membership mails are mandatory. Every
  announcement to members goes through `announce_to_members` (polls, themes, questionnaires, new séances, news):
  it records the in-app notification for everybody and returns only those who want the email.
  Read notifications older than 180 days are purged by the `purge_notifications` job.
- **Reminders**: `session_reminders` (the day before, to everyone registered), `feedback_reminders` (the day after a
  séance, attendees who did not rate yet), and a new séance is announced when it is created.
- **News feed** (`/api/v1/news`): read by every member; published, and edited by their author or an admin, by the
  Bureau, commission leaders and admins. Publishing notifies through the center.
- **Calendar** (`/api/v1/calendar`): `GET /subscription` gives a private link (https and webcal) to an iCalendar
  feed of the séances and of the deadlines members act on (end of a poll, a questionnaire, theme proposals).
  The token is the key, rotating it kills the old link, and it is masked in the application logs. A guest only
  gets the séances they are invited to. Contribution due dates are not part of it (Treasury is a separate project).
- **Pilotage** (`/api/v1/pilotage/association`, `/secretariat`): two dashboard levels. Every figure is
  `{value, drilldown, alert}`: `drilldown` is the API list the number counts. The indicators are a first proposal
  to be settled with the commissions (EM-131); they live in `pilotage_service.py`.
- **One definition of the counters** (`member_counts.py`): active, suspended, left, total, administrators and guests
  are computed in one place for the dashboards, the admin users page and the members management page.
- **Resource openings** (`/api/v1/resource-stats`, admins only): openings per resource and per member, a repeat
  within 10 minutes counts once, guests are not tracked.
- **Commission pages** (`/api/v1/commissions/{id}/page`, `/works`, `/media`): description, members, ongoing work,
  pictures, PDFs and links. The leader and admins manage them. A **closed** commission (the Bureau) takes no
  application and its page is private to its people and the admins; admins close one with `PUT .../closed`.

- **Governance** (`/api/v1/governance`): who holds the four offices of the Bureau (appointed by admins, traced), the
  leader of each commission, and governance documents (PDF, 10 MB, checked on content). Minutes of general
  assemblies are for every member, minutes of Bureau meetings for the Bureau and the admins.
- **Bureau commission** (EM-134): `python scripts/ensure_bureau_commission.py` creates the closed Bureau commission
  if none exists, and closes an existing one. Idempotent; it acts on the database `.env` points to, so run it
  deliberately on the environment you mean.

## Going to production

- Every existing member is blocked (403 `OBLIGATIONS_PENDING`) until they fill the required profile fields and accept
  the image rights form. Announce it first; `OBLIGATIONS_GATE_ENABLED=false` lifts the gate if needed.
- Set `CRON_SECRET` (the daily tick at 08:30 UTC is in `vercel.json`) and `R2_PUBLIC_BASE_URL` (profile photos).
- Run `scripts/ensure_bureau_commission.py` once, then appoint the offices at `PUT /governance/offices/{office}`.
- Apply the migrations on the preprod database first and log in once with a real code.

## Decisions taken while building, to confirm

- Guests stay closed to resources outside their séance detail (as decided in an earlier fix).
- Admins keep the right to validate or refuse guests next to the Integration commission.
- `left` is the status for a member removed from the association.
- The people notified at a validation are the Secretariat and the Integration leaders.
- A member can keep their skills out of the leaders' search by setting them to private.
- `GET /sessions/{id}/groups` and `GET /locations` required no login: they now do.

## Known limits

- OTP rate limiting is per email address in the database, not per IP (the API runs serverless).
- Absence alerts are not mailed yet and are not closed automatically when the person comes back.
- The token is still kept in `localStorage` by the frontend.
