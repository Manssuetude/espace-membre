# Releasing the v2 backend (EM-112)

Runbook for putting the v2 backend on the preprod database first, then production. The v2 only goes to
production after the preprod acceptance (EM-111). Run every step on preprod before production.

## Before

1. **Freeze and tag.** Merge the v2 pull request into a release branch, tag the commit.
2. **Back up the database.** Supabase: take a backup and note the time (point in time recovery makes the
   exact minute restorable), or `pg_dump` the `public` schema. Keep the dump until the first week is over.
3. **Check the environment.** On the Vercel backend project:
   - `SECRET_KEY` set explicitly (a missing one is regenerated per instance and logs everybody out)
   - `CRON_SECRET` set (without it `/api/v1/cron/tick` stays closed)
   - `R2_*` and `R2_PUBLIC_BASE_URL` (profile photos, mail attachments, documents)
   - `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `FRONTEND_BASE_URL`
   - `CORS_ORIGINS` contains the frontend domain
   - leave `OBLIGATIONS_GATE_ENABLED` unset (on) unless you decide otherwise (see "Existing members")
4. **Tell the members.** At the first login after the release every member must fill their phone, date of
   birth and emergency contact, and accept the image rights form. Announce it beforehand.

## Migrate

```bash
cd manssu_backend-main
alembic current            # must show c7d8e9f0a1b2 (the last migration before the v2)
alembic upgrade head       # 19 migrations, all additive
alembic current            # must show the single head
```

What they do to existing data:

| Change | Effect on existing data |
|---|---|
| `otps` | emptied (clear text codes of at most 10 minutes), the column now stores a hash; people mid login ask a new code |
| `users` | new nullable columns (profile, calendar token, markers), nothing rewritten |
| `sessions`, `commissions` | new nullable or defaulted columns |
| every other change | new tables, empty |

Nothing existing is deleted or converted, so there is no data to carry over. RLS is enabled on every new table.

## After the migration

1. Run `python scripts/ensure_bureau_commission.py` once (creates the closed Bureau commission).
2. Appoint the four offices with `PUT /api/v1/governance/offices/{president|vice_president|secretary|treasurer}`.
3. Create the Secretariat, Integration, Communication Digitale commissions if they do not exist: access rights
   are matched on these names (ignoring case and accents).
4. Smoke test on **preprod only**: `python scripts/smoke_v2.py` (refuses to run on production).
5. Look at the first daily tick: `GET /api/v1/cron/tick` with the secret answers 200 and lists the jobs.
6. Log in with a real code, open Swagger at `/docs`, send a test mail (welcome mail preview, a séance reminder).

## Existing members

All existing members are blocked (403 `OBLIGATIONS_PENDING`) until they complete their profile and accept the
form. That is intended (CDC section 7 and 11). If it must be eased for a day, set
`OBLIGATIONS_GATE_ENABLED=false` and redeploy, then switch it back: nothing is lost, the gate only reads.

## Watch during the first days

- Vercel function logs: the `SLOW REQUEST` warnings (over 1.5 s) and the `Scheduled job ... failed` errors.
- The `Server-Timing` header of the members list in the browser, to settle the members list speed question.
- Mails: Resend dashboard (bounces) after the welcome and reminder mails.
- A cron answering 500 means a job failed: the body says which one.

## Roll back

Prefer **restoring the backup** if members already used the v2 (new data would be lost either way).

If nothing was written yet (a failed deploy right after the migration):

```bash
alembic downgrade c7d8e9f0a1b2    # verified: each v2 migration downgrades and upgrades again
```

Downgrading drops the v2 tables and columns (audit trail, presence, notifications, profile fields...), so it
destroys whatever was entered since. Redeploy the previous backend version first, then downgrade.

Sessions issued by the v2 carry a `jti`; the previous version ignores it, so nobody is logged out by a rollback.
