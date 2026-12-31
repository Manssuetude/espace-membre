-- =============================================================================
-- EM-065 : test du rôle em_api, sur une base migrée (alembic upgrade head).
-- =============================================================================
-- Lancé par la CI après les migrations sur base vide, avec un superutilisateur :
--   psql -v ON_ERROR_STOP=1 -f tests/sql/role_em_api_test.sql
-- Tout se passe dans une transaction annulée à la fin : aucune donnée ne reste.
-- Chaque contrôle affiche « OK … » ; le premier échec arrête le script (exception).
--
-- Faux schémas bureau et tresorerie : la CI n'applique pas les migrations de
-- l'EB. Ils servent à prouver qu'em_api n'a aucun droit sur un schéma de l'EB,
-- même par défaut.
-- =============================================================================

begin;

create schema if not exists bureau;
create schema if not exists tresorerie;
create table if not exists bureau.objet_eb_fictif (id int);
create table if not exists tresorerie.objet_eb_fictif (id int);

do $$
declare
  r record;
  n int;
  -- Droits attendus, repris des migrations 27ec4af28567, 534af3be8470, 9e1f3a5c7b20, b3d5f7a9c1e2 et c5e7a9b1d3f4 (et du tableau qui_ecrit_quoi.csv).
  expected_write text[] := array[
    -- v2
    'activity_templates','session_objectives','work_groups','work_group_members',
    'commission_applications','poll_votes',
    'questionnaire_responses','questionnaire_answers','themes',
    'books','book_requests','book_loans','book_wishlist_items','book_notifications',
    'award_nominations','award_votes','users','otps','session_registrations',
    'resources','feedbacks','member_consents','session_attendances','resource_reads',
    'event_registrations','announcement_reads','notifications','notification_preferences',
    'push_subscriptions','email_daily_counters','calendar_feeds',
    'taskforces','taskforce_members','taskforce_tasks',
    -- EM-008 (migration 534af3be8470)
    'member_sessions',
    -- admin v1, jusqu'à la fin d'EM-026 (sessions, locations, commissions et
    -- commission_members retirés par 9e1f3a5c7b20 ; sondages, questionnaires, fenêtres de
    -- thèmes et Awards par b3d5f7a9c1e2) ; award_candidates suit les commissions actives
    'award_candidates'];
  -- UPDATE sans INSERT (b3d5f7a9c1e2) : le cron des Awards marque une annonce comme envoyée,
  -- l'inscription d'un invité marque son invitation comme utilisée.
  expected_update_only text[] := array['award_settings','session_invites'];
  -- INSERT sans UPDATE (b3d5f7a9c1e2) : le membre fait une demande, l'EB y répond.
  expected_insert_only text[] := array['invitation_requests'];
  expected_delete text[] := array[
    -- v2
    'otps','session_registrations','poll_votes','award_nominations','books','book_wishlist_items',
    -- EM-008 : purge des sessions terminées (cron)
    'member_sessions',
    -- le membre retire sa candidature
    'commission_applications',
    -- EM-071 (c5e7a9b1d3f4) : Activités refait les groupes et retire un absent
    'work_groups','work_group_members',
    -- admin v1, jusqu'à la fin d'EM-026 (séances, objectifs, groupes, sondages, commissions,
    -- membres de commission, salles et membres retirés par 9e1f3a5c7b20) ; resources sert
    -- aussi au membre d'une commission qui retire une ressource (EM-021)
    -- (thèmes, questionnaires et Awards retirés par b3d5f7a9c1e2, sauf award_candidates)
    'activity_templates','resources','feedbacks','award_candidates'];
  -- Seul objet de public auquel em_api n'a aucun droit.
  no_access text[] := array['guest_decisions'];
begin
  -- 1. Attributs du rôle
  select * into r from pg_roles where rolname = 'em_api';
  if not found then raise exception 'ÉCHEC : le rôle em_api n''existe pas'; end if;
  if not (r.rolcanlogin and r.rolbypassrls) or r.rolsuper or r.rolcreaterole or r.rolcreatedb
     or r.rolinherit or r.rolreplication then
    raise exception 'ÉCHEC : attributs inattendus pour em_api';
  end if;
  if r.rolconnlimit <> 20 then raise exception 'ÉCHEC : em_api devrait avoir 20 connexions au plus'; end if;
  raise notice 'OK 1 : em_api login bypassrls, sans superutilisateur, createrole, createdb, 20 connexions';

  -- 2. Lecture : toute table et vue de public, sauf guest_decisions
  select count(*) into n from pg_class c join pg_namespace s on s.oid = c.relnamespace
   where s.nspname = 'public' and c.relkind in ('r', 'v')
     and c.relname <> all (no_access)
     and not has_table_privilege('em_api', c.oid, 'SELECT');
  if n > 0 then raise exception 'ÉCHEC : % objet(s) de public sans SELECT pour em_api', n; end if;
  if has_table_privilege('em_api', 'public.guest_decisions', 'SELECT') then
    raise exception 'ÉCHEC : em_api ne doit pas lire guest_decisions';
  end if;
  raise notice 'OK 2 : SELECT sur public (sauf guest_decisions)';

  -- 3. INSERT et UPDATE : exactement la liste attendue
  for r in
    select c.relname,
           has_table_privilege('em_api', c.oid, 'INSERT') as ins,
           has_table_privilege('em_api', c.oid, 'UPDATE') as upd
      from pg_class c join pg_namespace s on s.oid = c.relnamespace
     where s.nspname = 'public' and c.relkind in ('r', 'v')
  loop
    if r.relname = any (expected_update_only) then
      if r.ins or not r.upd then
        raise exception 'ÉCHEC : public.% devrait avoir UPDATE sans INSERT (insert %, update %)', r.relname, r.ins, r.upd;
      end if;
    elsif r.relname = any (expected_insert_only) then
      if r.upd or not r.ins then
        raise exception 'ÉCHEC : public.% devrait avoir INSERT sans UPDATE (insert %, update %)', r.relname, r.ins, r.upd;
      end if;
    elsif (r.relname = any (expected_write)) <> (r.ins and r.upd) or r.ins <> r.upd then
      raise exception 'ÉCHEC : INSERT/UPDATE inattendu sur public.% (insert %, update %)', r.relname, r.ins, r.upd;
    end if;
  end loop;
  raise notice 'OK 3 : INSERT et UPDATE sur les % tables attendues seulement', array_length(expected_write, 1);

  -- 4. DELETE : exactement la liste attendue
  for r in
    select c.relname, has_table_privilege('em_api', c.oid, 'DELETE') as del
      from pg_class c join pg_namespace s on s.oid = c.relnamespace
     where s.nspname = 'public' and c.relkind in ('r', 'v')
  loop
    if (r.relname = any (expected_delete)) <> r.del then
      raise exception 'ÉCHEC : DELETE inattendu sur public.% (%)', r.relname, r.del;
    end if;
  end loop;
  raise notice 'OK 4 : DELETE sur les % tables attendues seulement', array_length(expected_delete, 1);

  -- 5. Ni TRUNCATE, ni REFERENCES, ni TRIGGER
  select count(*) into n from information_schema.role_table_grants
   where grantee = 'em_api' and privilege_type in ('TRUNCATE', 'REFERENCES', 'TRIGGER');
  if n > 0 then raise exception 'ÉCHEC : % droit(s) TRUNCATE, REFERENCES ou TRIGGER', n; end if;
  raise notice 'OK 5 : ni TRUNCATE, ni REFERENCES, ni TRIGGER';

  -- 6. Hors de public : rien, sauf SELECT sur les 4 vues que la migration de l'EB ouvre à
  --    l'EM (pas encore présentes en CI, où les migrations de l'EB ne sont pas appliquées).
  select count(*) into n from information_schema.role_table_grants
   where grantee = 'em_api' and table_schema <> 'public'
     and not (privilege_type = 'SELECT' and table_schema || '.' || table_name = any (array[
       'tresorerie.v_situation_membre', 'tresorerie.v_mois_dus',
       'tresorerie.v_historique_cotisations', 'bureau.v_public_bureau']));
  if n > 0 then raise exception 'ÉCHEC : % droit(s) hors de public', n; end if;
  if has_table_privilege('em_api', 'bureau.objet_eb_fictif', 'SELECT')
     or has_table_privilege('em_api', 'tresorerie.objet_eb_fictif', 'INSERT') then
    raise exception 'ÉCHEC : em_api a un accès à bureau ou tresorerie';
  end if;
  if has_schema_privilege('em_api', 'public', 'CREATE') then
    raise exception 'ÉCHEC : em_api peut créer des objets dans public';
  end if;
  raise notice 'OK 6 : rien sur bureau ni tresorerie (hors les 4 vues de l''EM), aucun CREATE dans public';
end
$$;

-- 7. Essais réels sous em_api : ce qui doit passer passe, le reste est refusé.
set local role em_api;

do $$
begin
  -- RLS active sans règle : em_api la traverse (bypassrls).
  insert into public.otps (id, email, code_hash, expires_at, attempts)
    values (gen_random_uuid(), 'toto@example.com', 'x', now() + interval '10 minutes', 0);
  delete from public.otps where email = 'toto@example.com';
  raise notice 'OK 7a : insert et delete sur otps (RLS traversée)';

  begin
    insert into bureau.objet_eb_fictif values (1);
    raise exception 'ÉCHEC : écriture permise dans bureau';
  exception when insufficient_privilege then null;
  end;
  begin
    insert into tresorerie.objet_eb_fictif values (1);
    raise exception 'ÉCHEC : écriture permise dans tresorerie';
  exception when insufficient_privilege then null;
  end;
  raise notice 'OK 7b : écriture refusée dans bureau et tresorerie';

  begin
    truncate public.otps;
    raise exception 'ÉCHEC : TRUNCATE permis';
  exception when insufficient_privilege then null;
  end;
  begin
    create table public.objet_eb_fictif (id int);
    raise exception 'ÉCHEC : CREATE TABLE permis';
  exception when insufficient_privilege then null;
  end;
  begin
    alter table public.users add column objet_eb_fictif int;
    raise exception 'ÉCHEC : ALTER TABLE permis';
  exception when insufficient_privilege then null;
  end;
  begin
    delete from public.guest_decisions;
    raise exception 'ÉCHEC : DELETE permis sur guest_decisions';
  exception when insufficient_privilege then null;
  end;
  begin
    delete from public.invitation_requests;
    raise exception 'ÉCHEC : DELETE permis sur invitation_requests';
  exception when insufficient_privilege then null;
  end;
  raise notice 'OK 7c : TRUNCATE, CREATE, ALTER et DELETE hors liste refusés';
end
$$;

rollback;
