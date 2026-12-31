# Historique

## 2026-12-31 · EM-024 · Correction d'un identifiant de commit

- 536f6e0 / 4f3c54d (feat EM-018) : relève en réalité d'EM-024, Awards par édition.
  Le message est gardé tel quel dans `develop`, sans réécriture de l'historique.

## 2026-12-29 · EM-066 · Un projet Vercel en Services

Branche `feature/EM-066-vercel-services`, PR vers `develop`. Même topologie que l'EB.

- `vercel.json` à la racine : services `web` (Vite) et `api` (FastAPI, `app.main:app`, 60 s),
  `/api/(.*)` vers l'API, repli SPA par une règle de la racine (adresse sans extension vers
  `index.html` de `web`), région `dub1`, cron `GET /api/v1/awards/cron/tick`. Pas
  d'`ignoreCommand` (cassait l'installation de l'API dans l'EB) : Ignored Build Step dans le
  tableau de bord. Pas de réécriture dans `services.web` (renvoyait les images vers `index.html`).
- API : `/api/health` et `/api/v1/health` (lecture de `public.users`, 503 sans détail), docs sous
  `/api/docs` hors production, `NullPool` et `application_name` sur le transaction pooler (6543),
  Python 3.12 (`api/.python-version`).
- Front : appels en relatif par défaut ; `VITE_BACKEND_URL` facultative, pour le local.
- `api/vercel.json` et `web/vercel.json` gardés : `main` et les deux projets v1 n'en changent pas.
- Docs : décision `docs/decisions/0001-un-projet-vercel-services.md` ; README, « Environnements »
  (variables en Preview pour `develop`, création du projet, Ignored Build Step, vérifications,
  domaine pour Bertha) ; tests `api/tests/test_vercel_services.py`.

## 2026-12-28 · EM-065 · Rôle de connexion em_api

Branche `feature/EM-065-role-em-api`, PR vers `develop`.

- Révision `27ec4af28567` : rôle `em_api` (`login bypassrls`, 20 connexions, `statement_timeout`
  15 s), sans mot de passe dans le dépôt. Droits de `qui_ecrit_quoi.csv` sur `public` : écriture
  sur ce que l'EM écrit, lecture sur ce qu'il lit, DELETE là où le code supprime ; ni TRUNCATE ni
  DDL ; rien sur `bureau` ni `tresorerie`. Bloc transitoire pour l'admin v1, retiré par EM-026.
- `DATABASE_URL` facultative : l'API refuse de démarrer en `development` si elle utilise
  `postgres` ou vise la prod (`app/core/connection_guard.py`). Alembic refuse les commandes
  d'écriture connecté en `em_api`. Erreurs de config sans les valeurs (`hide_input_in_errors`).
- Tests : `tests/sql/role_em_api_test.sql` (CI, après les migrations), cohérence migration et
  tableau (`tests/test_role_em_api.py`), et toute la suite pytest relancée connectée en `em_api`.
- `qui_ecrit_quoi.csv` : `activity_templates`, `session_objectives`, `work_groups`,
  `work_group_members` écrites par l'EM ; `echeance` et `paiement` lues par l'EM via les vues ;
  `guest_limit_exceptions` lue par l'EM via `guest_invitation_counts`. La copie de l'EB suit dans
  la PR de l'EB qui ouvre les 4 vues à `em_api`.
- README, « Migrations » : règle 9 (droits d'`em_api` dans la migration d'une nouvelle table) et
  mise en place d'`em_api` sur la dev.

## 2026-12-28 · EM-066 · Renommage des dossiers : `api/` et `web/`

Branche `feature/EM-066-renommage-dossiers`, PR vers `develop`. Même forme que le dépôt de l'EB.

- `manssu_backend-main/` devient `api/`, `manssu_frontend-main/` devient `web/` (`git mv`,
  l'historique suit). Aucune modification de code ; les deux `vercel.json` suivent leur dossier.
- Chemins mis à jour : CI, script `prepare` et hooks Husky, README, CLAUDE.md (×3), CONTRIBUTING,
  `docs/`. `.gitleaksignore` garde les anciens chemins : ce sont les empreintes de commits passés.
- **L'ancien projet Vercel de dev ne construit plus `develop`** (son Root Directory
  `manssu_*-main` n'existe plus). Il est remplacé par le nouveau projet en Services d'EM-066.
- **Mise en production** : `main` ne change pas maintenant. Quand `develop` sera fusionnée dans
  `main`, les projets de prod v1 perdront aussi leur Root Directory : soit la prod est déjà sur le
  projet en Services (EM-066), soit leur Root Directory passe à `api` et `web` le même jour.
- **Sur un clone existant**, après `git pull`, depuis la racine du dépôt :

  ```bash
  rm -rf api/.venv && python3.12 -m venv api/.venv
  api/.venv/bin/pip install -r api/requirements.txt
  (cd web && npm run prepare)   # core.hooksPath pointe alors vers web/.husky/_
  ```

## 2026-12-28 · EM-007 · Failles de l'audit : ressources, codes de connexion, journaux

Branche `feature/EM-007-failles-audit`, PR vers `develop`.

- **Ressources** : `PATCH /resources/{id}` réservé à l'auteur ou à un admin v1, 403 sinon.
  Les autres routes d'écriture des membres vérifiaient déjà le propriétaire.
- **Codes de connexion** (`app/services/otp_service.py`) : seule une empreinte HMAC-SHA256
  est stockée ; 5 codes faux bloquent l'adresse 15 min ; 5 codes par adresse et par heure ;
  même réponse pour toutes les adresses, mail envoyé en tâche de fond ; après un code juste,
  403 avec le motif (compte suspendu, accès invité terminé) et sans jeton ; lignes de `otps`
  de plus de 24 h supprimées. Révision `7473bf3a658f` : `otps.code` facultative.
- **Journaux** : une ligne par requête (identifiant, méthode, route, statut, durée) et en-tête
  `X-Request-ID` ; plus de corps, d'en-têtes, de paramètres d'URL ni d'IP ; adresses et jetons
  masqués par tous les handlers (`app/core/log_privacy.py`) ; plus de code ni de nom dans les
  logs de `email_service.py`.
- **Front** : texte générique après la demande de code, motif affiché après un code juste
  refusé (403), bouton « Renvoyer le code » relié à l'API.

## 2026-12-28 · EM-007 · Migration RLS sur toutes les tables de public

Branche `feature/EM-007-rls-migration`, PR vers `develop`.

- Révision `e0839111506f` : `ENABLE ROW LEVEL SECURITY` sur les 27 tables de `public` qu'aucune
  migration ne couvrait (dont `alembic_version`). Idempotente, sans règle ni changement de droits ;
  `downgrade` volontairement vide. Reprend l'intention de la PR #3.
- CI : échec si une table de `public` n'a pas la RLS après `alembic upgrade head` sur base vide.
- README, « Migrations » : règle 8, toute nouvelle table de `public` active la RLS dans sa migration.

## 2026-12-28 · EM-005 · Doc d'architecture de l'Espace Membre v2

Branche `feature/EM-005-doc-architecture`, PR vers `develop`.

- **`docs/ARCHITECTURE.md`** : rôle de l'EM (membres et invités, admin vers l'EB, admin v1
  gelé jusqu'à EM-026), schéma Mermaid et environnements dev / prod, propriété des schémas,
  qui écrit quoi par domaine, connexion et rôles (aujourd'hui / cible v2), organisation du
  code et où ajouter quoi, points d'attention EM-007, EM-009, EM-012.
- **README** : section « Espace Membre v2 » en tête (lien du guide de Bertha à compléter).
- **CLAUDE.md** : section « Règles v2 » ; rôles réécrits en v1 / v2 dans les trois CLAUDE.md.
- Docs v1 marquées : guides d'API du backend (bandeau v1 et écarts v2), `BACKEND_GUIDE.md`
  (obsolète en partie), `PROJECT_OVERVIEW.md` (espace admin obsolète), `DEV_V2.md` et
  `WORKFLOWS.md` (pas de préproduction, branches `front` et `back` hors d'usage, domaine
  `membres.manssuetude.com`).

## 2026-12-24 · COM-002, COM-008 · Procédure de migration commune et conventions

Branche `feature/COM-002-COM-008-migrations-conventions`, PR vers `develop`.

### Ce qui a été fait

- **Garde-fou prod** dans `alembic/env.py` (`app/core/migration_guard.py`) :
  `upgrade`, `downgrade`, `stamp` et tout appel d'Alembic depuis Python sont refusés
  avant connexion si l'hôte ou l'utilisateur contient la référence du projet de prod,
  sauf avec `ALLOW_PROD_MIGRATION=oui`. 40 tests.
- **README, section « Migrations »** : règles communes avec la procédure EB, application
  en dev pas à pas, échec, production (Wilfried seul), garde-fou ; `.env` des devs
  toujours sur la dev.
- **CONTRIBUTING.md** (partie commune EM/EB + section API et nommage de l'EM), modèle de PR.
- **CI** : `gitleaks` sur tout l'historique, refus de `Co-Authored-By`, et `pytest` avec
  un Postgres 16 (l'historique des migrations est d'abord appliqué sur une base vide).
- Exemple de JWT des docs remplacé par `<JWT>` ; occurrences historiques dans `.gitleaksignore`.
- `.env.devdb` et `.env.prod` ignorés par Git.

### Test du filtre de schémas sur la base de dev (à `d8e9f0a1b2c3`)

- Avec le filtre : 79 différences, **toutes dans `public`**.
- Sans le filtre : 339 différences, dont **76 `remove_table`** dans `auth`, `storage`,
  `realtime`, `vault`, `supabase_migrations`, `bureau` et `tresorerie`.

### Points à connaître

- `alembic check` n'est pas encore vide : les 79 différences de `public` sont un écart
  entre les modèles et le schéma migré, antérieur à cette branche (46 opérations d'index
  `ix_` contre `idx_`, 33 colonnes NOT NULL en base mais nullables dans les modèles).
  Alignement des modèles, sans migration, dans une PR séparée (COM-002).
- La procédure de migration de Bertha est dans le dépôt EB, `supabase/README.md`
  (présente dans `develop`) ; le README y renvoie.
- `alembic upgrade head --sql` (mode hors ligne) échoue sur une migration qui lit la base.
- `.env.dev.example` contient `OBLIGATIONS_GATE_ENABLED`, inconnue de la config de `develop` :
  un `.env` copié tel quel fait échouer le démarrage (« Extra inputs are not permitted »).
  Retirée dans la PR suivante (alignement des modèles).

## 2026-12-24 · EM-006, COM-002, COM-004 · Schéma public v2

Branche `feat/em-006-schema-v2`, PR vers `dev` (fusionnée ; la branche de la v2 est désormais `develop`, voir EM-003). Révision Alembic
`d8e9f0a1b2c3_workspace_v2_public_schema`, après `c7d8e9f0a1b2`.

### Ce qui a été fait

- **Une seule migration Alembic** amène le schéma `public` à la v2, d'après
  `docs/schema-workspace/` (README.md, et dictionnaire.csv pour les lignes où
  Schéma = public). La v1, qui tourne encore sur `main`, n'est pas cassée : la
  migration ajoute, elle ne supprime rien.
- **8 tables existantes modifiées** :
  - users : 11 colonnes de profil et d'annuaire, plus les CHECK sur `role` et `status` ;
  - otps : `code_hash`, `attempts`, `locked_until` ;
  - commissions : `kind`, et une seule ligne Bureau ;
  - commission_members : `role`, `left_at` ;
  - session_registrations : `source` ;
  - session_invites : `origin` ;
  - resources : `kind` ;
  - feedbacks : suivi de traitement et réponse.
- **23 nouvelles tables**, avec clés, CHECK et index uniques partiels. La RLS est
  activée sans policy : seule l'API y accède.
- **Trigger** `public.set_updated_at()` sur les 6 tables qui ont `updated_at`.
- **4 vues** en `security_invoker` : `active_members`, la seule définition d'un
  membre actif (COM-004), `member_current_consents`, `directory_members` et
  `guest_invitation_counts`.
- **Modèles SQLAlchemy** des tables v2 et nouvelles colonnes des modèles v1, dans
  le même commit que la migration.
- **`alembic/env.py`** : `include_schemas=True` et `include_name`, qui limite
  Alembic au schéma `public`. Les schémas `bureau` et `tresorerie` de l'EB, et
  ceux de Supabase, sont ignorés (COM-002). L'import manquant de
  `app.models.questionnaire` a aussi été ajouté : sans lui, un autogenerate
  proposait de supprimer les 5 tables des questionnaires.
- **`docs/schema-workspace/`** est versionné comme référence du schéma.

### Arbitrages (validés)

- `users.role` accepte encore `admin` et `super_admin`. Le script de mise en
  production resserrera la contrainte à `('guest','member')`.
- `otps.code_hash` reste nullable tant que la v1 écrit des codes en clair.
- `session_invites.expires_at` existait déjà : seule `origin` est ajoutée.
- commission_members : l'index unique complet `(commission_id, user_id)` est
  remplacé par le même index limité aux appartenances actives
  (`left_at IS NULL`). Un index partiel interdit aussi plus d'un leader actif et
  plus d'un vice actif par commission. C'est le seul objet supprimé, et le
  nouvel index accepte tout ce que l'ancien acceptait.
- `guest_invitation_counts` écrit la limite de 3 en dur. Le réglage vit dans le
  schéma de l'EB, créé après cette migration (ordre EM puis EB).
- `directory_members` : toujours visibles, id, prénom, nom, photo, bio, date
  d'adhésion, `what_i_do`, `skills`, `needs` et les commissions actives. Les 7
  clés de `directory_visibility` sont au choix du membre. `emergency_contact`,
  `address` et `postal_code` n'y figurent jamais.
- Laissés à l'API, car impossibles en CHECK :
  - « qr exige une inscription » (session_attendances) ;
  - « membre seulement » (event_registrations) ;
  - le type de `announcement_targets.target_id`, qui n'a donc pas de clé
    étrangère ;
  - les préférences qui ne se désactivent pas (EM-053).

### Tests (en local, Postgres vide, données fictives)

- `upgrade head` depuis zéro, `downgrade -1`, puis `upgrade head`. Après le
  downgrade, le schéma est identique à celui de la v1. Après le second upgrade,
  il est identique au premier (comparaison des `pg_dump -s`).
- Autogenerate, avec des tables factices dans `bureau` et `tresorerie` : aucune
  proposition sur ces schémas, et **aucun écart de plus que sur la v1**.
  - Le code v1 présente déjà 80 écarts entre ses modèles et sa base (noms
    d'index, nullabilité) : la liste est identique avant et après EM-006.
  - Sans `include_name`, l'autogenerate propose bien de supprimer les deux
    tables factices.
- Tests existants (35) :
  - ils passent avec les modèles v2 ;
  - ils passent aussi avec le **code v1** d'origine, lancé contre une base migrée
    par Alembic.
- Essai SQL des contraintes, avec des données fictives :
  - refusés : rôle et statut invalides, deuxième leader actif, doublon actif,
    deuxième Bureau, refus sans motif, projet clos sans bilan, échéance avant le
    début, cible « commission » sans id ;
  - acceptés : retour dans une commission après l'avoir quittée, OTP v1 sans
    `code_hash`, rôle `super_admin` ;
  - le trigger `updated_at` et les 4 vues donnent le résultat attendu.

### Points à connaître

- Le **downgrade échoue** si un membre a quitté puis réintégré une commission :
  l'ancien index unique complet ne peut pas contenir cet historique. La
  transaction est annulée et la base reste en v2. Il faut nettoyer ces lignes
  avant de redescendre.
- Avec le code v1 sur le schéma migré, le `drop_all` de fin de tests échoue,
  car les vues v2 dépendent de commission_members. Les tests eux-mêmes passent.
- Rien n'a été appliqué sur Supabase. L'application en dev se fait à la main avec
  `alembic upgrade head`.
- La reprise des données v1 se fera dans le script de mise en production, à part
  (README §7).
- La procédure de migration de Bertha n'a pas été trouvée dans le dépôt.
