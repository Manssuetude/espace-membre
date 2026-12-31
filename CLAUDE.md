# CLAUDE.md

Point d'entrée de **toute IA de code** (Claude Code, Copilot, Cursor, Codex, Gemini, etc.) et de tout nouveau développeur dans ce dépôt : `AGENTS.md` et `GEMINI.md` y renvoient. Lire ensuite [`CONTRIBUTING.md`](CONTRIBUTING.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) et [`docs/schema-workspace/`](docs/schema-workspace/README.md).

## Comment travailler (mêmes règles que l'EB)

- **Une tâche = un identifiant** du [backlog](https://docs.google.com/spreadsheets/d/1Tetfd3cV0ZIY6Fl_vH0OW929VuKNFaqWArpgcHeF3aI/edit) : `EM-xxx`, `EB-xxx` ou `COM-xxx`. Le Sheet est la seule source ; vérifier les dépendances d'une tâche avant de commencer, et le tenir à jour (CONTRIBUTING, section 3).
- **Ne rien inventer** : une règle, une colonne ou un comportement non documenté se demande à Wilfried, l'IA ne le tranche pas seule.
- **Plan avant le code** : pour une tâche du backlog, présenter le plan (fichiers, migration oui ou non, tests) et le faire valider avant d'écrire le code.
- **Migrations** : l'IA n'en applique aucune, même en dev, et ne touche jamais à la production. Elle donne la commande ; Wilfried l'applique, et la PR attend son application.
- **Jamais de secret ni de donnée réelle** dans le code, les tests, les docs ou la conversation.
- **Journal** : une action importante (fonctionnalité, décision d'architecture, migration, configuration) s'ajoute à `HISTORY.md` : date `AAAA-MM-JJ`, résumé et raison, fichiers touchés.
- **Langue** : documentation, messages d'erreur et textes d'écran en français ; le code en anglais.

## Project Overview

**Espace Membre Manssuétude** est la plateforme des membres et des invités de l'association Manssuétude (association intellectuelle française). En v2, l'administration part dans l'Espace Bureau : voir « Règles v2 » ci-dessous et [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). C'est un mono-repo à deux applications indépendantes :

- **`api/`** — API REST **FastAPI** (Python), SQLAlchemy + Alembic, PostgreSQL (local en dev, Supabase en prod). Authentification par **OTP e-mail + JWT**. Stockage fichiers sur **Cloudflare R2**. Servie en prod sur `https://apis.manssuetude.com`.
- **`web/`** — SPA **React 18 + TypeScript + Vite**, Tailwind CSS, React Router, TanStack Query, axios. Déployée sur **Vercel** (`https://membres.manssuetude.com`).

Le frontend consomme exclusivement l'API backend via axios. Aucune logique métier ni accès DB côté front.

## Règles v2 (Manssuétude Workspace)

L'architecture v2 est décrite dans [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) : la lire avant de coder une fonction. L'EM est l'application des membres et des invités ; toute l'administration est dans l'Espace Bureau (dépôt `Espace-Bureau`).

- **Ne créer aucun écran ni aucune route d'administration dans l'EM.** L'admin v1 existant (`src/pages/admin/`, routes sous `get_current_admin` / `get_current_super_admin`) reste en place jusqu'à EM-026, mais on n'y ajoute rien et on ne l'étend pas.
- **Respecter [`docs/schema-workspace/qui_ecrit_quoi.csv`](docs/schema-workspace/qui_ecrit_quoi.csv).** Avant de coder une écriture, vérifier que la table (ou la partie de table) est écrite par l'EM. Une action n'est codée que dans une seule application : si c'est l'EB qui écrit, l'écran et la route vont dans l'EB.
- **Toute modification de schéma passe par une migration**, selon [`CONTRIBUTING.md`](CONTRIBUTING.md) et la section « Migrations » du README : Alembic pour `public`, avec l'accord des deux équipes pour une table partagée et la mise à jour de `docs/schema-workspace/` dans la même PR. Ne jamais toucher aux schémas `bureau` et `tresorerie` (propriété de l'EB), ni modifier une base à la main.
- **Déploiement** : un seul projet Vercel en Services décrit par le `vercel.json` de la racine (EM-066, [`docs/decisions/0001-un-projet-vercel-services.md`](docs/decisions/0001-un-projet-vercel-services.md)). Jamais d'`ignoreCommand` dans un `vercel.json` (il casse l'installation de l'API) ; ne pas supprimer `api/vercel.json` ni `web/vercel.json` avant la mise en production (projets v1).
- **Ne jamais lire, afficher, copier ni utiliser un fichier `.env.prod`** (voir « Environment Variables »).
- **Aucune donnée réelle de membre** dans les tests, les fixtures, les exemples, les docs ni les captures : noms et adresses fictifs (`toto@example.com`).
- Les réponses de l'API ne renvoient que les champs autorisés pour l'appelant (jamais l'adresse, le code postal ni le contact d'urgence à un autre membre).
- Quand la v1 et la v2 diffèrent, la référence est le backlog puis `docs/schema-workspace/` ; le CDC EM v2 n'est pas encore réaligné.

## Commands

### Backend (`api/`)

```bash
source .venv/bin/activate                  # Activer le venv (macOS/Linux)
pip install -r requirements.txt            # Installer les dépendances
uvicorn app.main:app --reload              # Dev server → http://localhost:8000
alembic revision --autogenerate -m "msg"   # Générer une migration
alembic upgrade head                       # Appliquer les migrations
pytest                                     # Tests
```

Docs auto : http://localhost:8000/docs (Swagger) · http://localhost:8000/redoc

### Frontend (`web/`)

```bash
npm install          # Installer les dépendances
npm run dev          # Dev server → http://localhost:5173
npm run build        # tsc + vite build (le typecheck est la 1re barrière)
npm run preview      # Prévisualiser le build
npm run lint         # ESLint (--max-warnings 0)
```

## Architecture

### Backend — architecture en couches (dépendances toujours descendantes)

```
API Route (app/api/v1/)         ← Route Handlers FastAPI, un fichier par domaine
  → Dependencies (app/dependencies.py)   ← auth JWT, get_current_user / _admin / _super_admin
  → Schema (app/schemas/)       ← validation Pydantic (entrée/sortie)
  → Service (app/services/)     ← logique métier
      → Model (app/models/)     ← SQLAlchemy ORM
          → Database (app/database.py)   ← session PostgreSQL
```

- **`app/api/v1/`** — un routeur par domaine, montés dans `app/main.py` sous `/api/v1/<domaine>`. Chaque route valide (Pydantic), vérifie l'auth (dépendances), délègue au service, renvoie un schéma.
- **`app/services/`** — logique métier ; un service par domaine (`*_service.py`). Seule couche autorisée à orchestrer plusieurs models.
- **`app/models/`** — modèles SQLAlchemy, un fichier par entité.
- **`app/schemas/`** — schémas Pydantic (validation + sérialisation), un fichier par domaine.
- **`app/core/`** — `config.py` (settings pydantic), `security.py` (JWT/hash), `cache.py`, `exceptions.py` (exceptions HTTP custom).
- **`app/main.py`** — app FastAPI, middleware CORS (avec support IP réseau local), middleware de journalisation (une ligne par requête : identifiant, méthode, route, statut, durée ; jamais de corps, d'en-tête ni de donnée personnelle, adresses et jetons masqués par `app/core/log_privacy.py`), montage des routeurs.

### Frontend — SPA par rôle

```
Page (src/pages/{auth,member,admin}/)
  → Hook TanStack Query (src/services/hooks/use*.ts)
      → API module (src/services/api/*.ts)
          → apiClient axios (src/services/api/client.ts)  ← baseURL, JWT, gestion erreurs globale
```

- **`src/services/api/client.ts`** — instance axios unique. Injecte le JWT (`localStorage.token`), gère les erreurs globalement (toasts sonner ; 401 → purge + redirection `/auth/login` ; 403 silencieux ; parsing des erreurs 422 FastAPI).
- **`src/services/api/`** — un module par domaine (fonctions d'appel API). `queryKeys.ts` centralise les clés TanStack Query.
- **`src/services/hooks/`** — hooks `use*` encapsulant TanStack Query (cache, invalidation).
- **`src/pages/`** — pages par rôle : `auth/`, `member/`, `admin/`.
- **`src/components/`** — composants réutilisables, dont `layouts/` (`MemberLayout`, `AdminLayout`), `ProtectedRoute`, `BlockGuestRoute`.
- **`src/contexts/`** — `AuthContext` (session, login OTP, invités), `PageTitleContext`, `UpcomingSessionsContext`.
- **`src/types/`** — types TS par domaine. **`src/utils/`** — helpers purs (dates, ressources, users…).

## Domaines fonctionnels

Domaines miroir entre back (`api/v1/`, `services/`, `models/`) et front (`services/api/`, `pages/`) :
**auth/users**, **sessions** (+ session_invites), **themes**, **resources** (+ feedbacks), **polls/sondages**, **questionnaires**, **commissions** (+ work_groups), **library/bibliothèque** (avec prêts), **locations**, **invites** (invitation_requests), **activity_templates/formats**, **dashboard**.

## Key Conventions

### Backend
- **Python + FastAPI**, SQLAlchemy 2.0, Pydantic v2. Validation à la frontière via schemas Pydantic.
- **Auth** — OTP e-mail (6 chiffres, expiration 10 min) → JWT (`HS256`, 7 jours) lié à une session `public.member_sessions` (claim `sid`, EM-008) : refusé après déconnexion, suspension ou 24 h sans activité. Dépendances : `get_current_user`, `get_current_admin`, `get_current_super_admin`, `get_optional_user`.
- **Rôles** — aujourd'hui (v1), `role` sur `User` : `super_admin` > `admin` > membre, et `guest` pour les invités. Cible v2 : `role` vaut `guest` ou `member`, et les droits d'administration viennent des rôles de l'Espace Bureau (`bureau.role_assignments`, `commission_permissions`). Statut : `active` ou `suspended`, seul `active` est authentifié. **Ne pas réintroduire d'accès admin par défaut, ni de nouvelle vérification `admin` / `super_admin`.**
- **Exceptions** — utiliser les exceptions custom de `app/core/exceptions.py` (`UnauthorizedException`, `ForbiddenException`, …).
- **Migrations** — toute évolution de schéma passe par une révision Alembic (`app/models/` → `alembic revision --autogenerate`). Ne jamais modifier la DB à la main.
- **E-mail** — OTP/invitations via Resend, voir `app/services/email_service.py`. Les envois groupés passent par `app/services/bulk_email_service.py` (lots Resend de 100, EM-012), jamais par une boucle d'envois un par un.
- **Fichiers** — uploads sur Cloudflare R2 via `app/services/r2_storage_service.py` (`USE_R2=True`).

### Frontend
- **TypeScript strict** (`strict`, `noUnusedLocals`, `noUnusedParameters`). Le build échoue au moindre warning ESLint.
- **Data-fetching** — toujours via un hook TanStack Query (`src/services/hooks/`), jamais d'appel axios direct dans un composant. Nouvel endpoint = module dans `services/api/` + hook + clé dans `queryKeys.ts`.
- **Styling** — Tailwind CSS uniquement. Palette (voir `tailwind.config.js`) : `primary #dc2626`, `secondary #f97316`, `accent #3b82f6`, `warning #eab308`, `success #10b981`. Police **Inter**.
- **Notifications** — `sonner` (toasts). Les erreurs API sont déjà gérées globalement dans `client.ts` — ne pas dupliquer un toast d'erreur générique.
- **Routing** — routes par rôle protégées par `ProtectedRoute` (auth) et `BlockGuestRoute` (bloque les invités). Layouts `MemberLayout` / `AdminLayout`.

## Environment Variables

**Never read, display, copy, source or use any `.env.prod` file** (today `api/.env.prod`). They are local, gitignored backups of the production variables, kept with `chmod 600`. No tool or code of the repo loads them (only `.env` is read) and none must start to: no `env_file` pattern, Vite mode or script that would pick them up. A developer's `.env` always points to dev, never to production.

### Backend (`.env`)
- `ENVIRONMENT` — `development` (DB locale) ou `production` (Supabase).
- DB locale : `LOCAL_DB_HOST/USER/PASSWORD/PORT/NAME`. DB prod : `DB_USER`, `DB_PASSWORD`, `SUPABASE_HOST`, `DB_PORT`, `DB_NAME`.
- `DATABASE_URL` (facultative, EM-065) : remplace les deux. L'API se connecte avec le rôle `em_api` (droits de `qui_ecrit_quoi.csv`), jamais avec `postgres` en `development` ; les migrations se lancent avec `postgres`.
- `SECRET_KEY` (JWT ; auto-généré si absent), `ACCESS_TOKEN_EXPIRE_MINUTES`.
- E-mail : `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `RESEND_FROM_NAME`.
- `CORS_ORIGINS` (CSV), `CORS_ALLOW_LOCAL_NETWORK`.
- R2 : `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_ENDPOINT_URL`, `R2_BUCKET_NAME`, `R2_PUBLIC_BASE_URL`.
- `FRONTEND_BASE_URL` (liens d'invitation), `GOOGLE_PLACES_API_KEY`.

### Frontend (`.env`)
- `VITE_BACKEND_URL` — URL de l'API (dev `http://127.0.0.1:8000`, prod `https://apis.manssuetude.com`).

## Database

PostgreSQL. Modèles dans `app/models/`, migrations versionnées dans `alembic/versions/` (appliquer avec `alembic upgrade head`). En dev, base Supabase de dev (`manssuetude-dev`) ; tests sur une base Postgres locale ; en prod, Supabase `espace-membre`. Schéma `public` à l'EM (Alembic), `bureau` et `tresorerie` à l'EB : voir [`docs/schema-workspace/`](docs/schema-workspace/README.md). Entités principales : User, Session (+ SessionInvite), Theme, Resource, Feedback, Poll, Questionnaire, Commission (+ WorkGroup), Library, Location, InvitationRequest, ActivityTemplate, OTP.

## Documentation

- **Backend** — guides détaillés par domaine dans `api/docs/` : `BACKEND_GUIDE.md`, `AUTH_AND_USER_API_GUIDE.md`, `INVITATION_FLOW.md`, `SESSIONS_API_GUIDE.md`, `THEMES_API_GUIDE.md`, `RESOURCES_AND_FEEDBACK_API_GUIDE.md`, `POLLS_API_GUIDE.md`, `QUESTIONNAIRES_API.md`, `COMMISSIONS_API.md`, `LIBRARY_API_GUIDE.md`, `LOCATIONS_API_GUIDE.md`, `ACTIVITY_TEMPLATES_API.md`, `GUEST_USER_RESTRICTIONS.md`, `AWARDS_API_GUIDE.md`.
- **Architecture v2** — [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ; schéma de données commun EM / EB : [`docs/schema-workspace/`](docs/schema-workspace/README.md).
- **Frontend** — `web/PROJECT_OVERVIEW.md` (v1), `README.md`. Les guides d'API sont ceux du backend (`api/docs/`).

## Git Commits

Never include `Co-Authored-By` or any Claude attribution in commit messages. Commits must only show the human author (the CI `commit-messages` job rejects them).

Conventions in [`CONTRIBUTING.md`](CONTRIBUTING.md): commits `type(ID): message` (`feat`, `fix`, `docs`, `chore`, `refactor`, `test`; ID = backlog ID such as `EM-016`), a series has its branch `serie/<nom-court>` from `develop`; each task has `feature/<ID>-court` / `fix/<ID>-court`, merged by PR into the series (one PR per task); at the end, one PR from the series to `develop` with `[deploy]` in its title. `main` only receives PRs from `develop`. Migrations: README, section « Migrations » (never run a write command against production; `alembic/env.py` refuses it without `ALLOW_PROD_MIGRATION=oui`).
