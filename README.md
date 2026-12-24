# Espace Membre Manssuétude

> Plateforme membre/administrateur de l'association Manssuétude — mono-repo API + SPA.

---

## Vision

Manssuétude est une association intellectuelle française. L'**espace membre** est l'outil interne où les adhérents gèrent leur profil, s'inscrivent aux sessions, proposent et consultent des thèmes de débat, accèdent aux ressources et à la bibliothèque, répondent aux sondages et questionnaires, et participent aux commissions/groupes de travail. Les administrateurs y pilotent l'ensemble : membres, invitations, contenus, statistiques.

C'est un projet **hobby / budget zéro** : toute l'infrastructure (hébergement, base de données, stockage, e-mail) tourne sur des offres gratuites ou à très faible coût.

---

## Structure du repo

Mono-repo Git contenant **deux applications indépendantes**, déployées séparément :

```
espace_membre/
├── manssu_backend-main/     API REST FastAPI (Python)
├── manssu_frontend-main/    SPA React + TypeScript
├── database/                 Scripts one-off DB (gitignoré, secrets locaux uniquement)
├── docs/                     Documentation transverse (workflows git, etc.)
└── .github/workflows/        CI GitHub Actions
```

Le frontend consomme **exclusivement** l'API backend via axios — aucune logique métier ni accès base de données côté client.

---

## Stack technique

| Couche              | Technologie                                                                 |
| -------------------- | ------------------------------------------------------------------------------ |
| Frontend             | React 18, TypeScript (strict), Vite, Tailwind CSS, React Router, TanStack Query, axios |
| Backend               | FastAPI (Python), SQLAlchemy 2.0, Alembic, Pydantic v2                        |
| Base de données       | PostgreSQL — locale en dev, [Supabase](https://supabase.com) en production    |
| Authentification      | OTP e-mail (code à 6 chiffres, expiration 10 min) → JWT (`HS256`, 7 jours)     |
| Stockage fichiers     | Cloudflare R2 (compatible S3)                                                  |
| Emails transactionnels| [Resend](https://resend.com) (API HTTP)                                       |
| Hébergement           | Vercel — 2 projets serverless séparés (root directory par app)                |
| CI                    | GitHub Actions (`.github/workflows/ci.yml`)                                   |
| Qualité frontend      | ESLint (0 warning toléré), Prettier, Husky (pre-commit/pre-push)              |

### Domaines de production

| App      | Domaine                                          |
| --------- | --------------------------------------------------- |
| Backend   | `https://apis.manssuetude.com`                      |
| Frontend  | `https://membre.manssuetude.com`                    |

---

## Architecture

### Backend (`manssu_backend-main/`) — couches à dépendances descendantes

```
API Route (app/api/v1/<domaine>.py)
  → Dependencies (app/dependencies.py)     ← get_current_user / _admin / _super_admin
  → Schema (app/schemas/<domaine>.py)      ← validation & sérialisation Pydantic
  → Service (app/services/<domaine>_service.py)  ← logique métier, seule couche orchestrant plusieurs models
      → Model (app/models/<entité>.py)     ← SQLAlchemy ORM
          → Database (app/database.py)     ← session PostgreSQL
```

`app/core/` regroupe la config (`config.py`, settings Pydantic), la sécurité (JWT/hash), le cache et les exceptions custom. `app/main.py` monte l'app FastAPI, le middleware CORS (avec support réseau local en dev) et les routeurs.

### Frontend (`manssu_frontend-main/`) — SPA par rôle

```
Page (src/pages/{auth,member,admin}/)
  → Hook TanStack Query (src/services/hooks/use*.ts)
      → Module API (src/services/api/*.ts)
          → apiClient axios (src/services/api/client.ts)  ← JWT, erreurs globales (toasts, 401 → logout)
```

Routes protégées par rôle (`ProtectedRoute`, `BlockGuestRoute`), layouts dédiés (`MemberLayout`, `AdminLayout`).

### Domaines fonctionnels (miroir back ↔ front)

`auth/users` · `sessions` (+ invitations de session) · `themes` · `resources` (+ feedbacks) · `polls/sondages` · `questionnaires` · `commissions` (+ work groups) · `library/bibliothèque` (+ prêts) · `locations` · `invites` (demandes d'invitation) · `activity_templates` · `dashboard`.

### Rôles & authentification

- Auth sans mot de passe : OTP envoyé par e-mail (Resend), échangé contre un JWT valable 7 jours
- Rôles hiérarchiques sur `User.role` : `super_admin` > `admin` > membre
- Seuls les comptes `status == "active"` sont authentifiés ; pas d'accès admin par défaut

---

## Installation rapide

### Backend

```bash
cd manssu_backend-main
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # renseigner les variables (voir la section ci-dessous)
alembic upgrade head
uvicorn app.main:app --reload
```

API sur `http://localhost:8000` — Swagger `/docs`, ReDoc `/redoc`.

### Frontend

```bash
cd manssu_frontend-main
npm install
cp .env.example .env   # VITE_BACKEND_URL=http://127.0.0.1:8000
npm run dev
```

SPA sur `http://localhost:5173`.

---

## Variables d'environnement

Détail complet dans les `.env.example` de chaque app :

- **Backend** — DB (locale ou Supabase), `SECRET_KEY`, Resend (`RESEND_API_KEY`/`FROM_EMAIL`/`FROM_NAME`), CORS, R2 (`R2_*`), `FRONTEND_BASE_URL`, Google Places
- **Frontend** — `VITE_BACKEND_URL`, `VITE_REACT_GOOGLE_PLACES_API_KEY`

⚠️ Aucun `.env` réel n'est commité (gitignoré dans les deux apps).

**Le `.env` local d'un développeur pointe toujours sur la base de dev, jamais sur la production.** Partir de `manssu_backend-main/.env.dev.example` (valeurs transmises à part). Les identifiants de production ne se trouvent que dans les variables d'environnement des projets Vercel et dans Bitwarden : ils ne sont jamais copiés sur un poste de dev. Un garde-fou refuse en plus toute migration Alembic qui viserait la prod (voir [Migrations](#migrations)).

---

## Scripts utiles

**Backend** (`manssu_backend-main/`)

| Commande                                    | Description                |
| --------------------------------------------- | ----------------------------- |
| `uvicorn app.main:app --reload`               | Lance l'API en local          |
| `alembic revision --autogenerate -m "msg"`    | Génère une migration         |
| `alembic upgrade head`                        | Applique les migrations      |
| `pytest`                                      | Lance les tests               |

**Frontend** (`manssu_frontend-main/`)

| Commande                | Description                       |
| ------------------------- | ------------------------------------ |
| `npm run dev`              | Lance Vite en local                  |
| `npm run build`            | `tsc --noEmit` + build Vite prod     |
| `npm run preview`          | Prévisualise le build                |
| `npm run lint`             | ESLint (`--max-warnings 0`)          |
| `npm run format:check`     | Vérifie le formatage Prettier        |

---

## Migrations

La base est partagée par deux applications. L'Espace Membre (ce dépôt) gère le schéma `public` avec Alembic. L'Espace Bureau gère les schémas `bureau` et `tresorerie` avec des fichiers SQL, selon la procédure de son dépôt : [`supabase/README.md`](https://github.com/Manssuetude/Espace-Bureau/blob/develop/supabase/README.md). Les deux procédures suivent les mêmes règles. La référence du schéma commun est [`docs/schema-workspace/`](docs/schema-workspace/README.md).

### Règles

1. **Toute modification de schéma passe par une migration, dans une pull request.** Alembic ici pour `public`, SQL dans le dépôt EB pour `bureau` et `tresorerie`. Jamais de modification à la main dans Supabase (éditeur SQL, Table Editor), en dev comme en prod.
2. **Une table partagée ne change pas sans l'accord des deux équipes.** Est partagée toute table de `public` que l'EB lit, référence ou écrit : voir [`qui_ecrit_quoi.csv`](docs/schema-workspace/qui_ecrit_quoi.csv) et les prérequis de la procédure EB (clés étrangères vers `users`, `commissions`, `sessions`, `events` ; vues sur `session_attendances`, `commission_members`, `event_registrations` ; triggers d'audit). `docs/schema-workspace/` est mis à jour **dans la même PR** que la migration.
3. **Une migration déjà appliquée n'est jamais modifiée**, même pour une faute de frappe : on écrit une nouvelle migration.
4. **Supprimer ou renommer une colonne prend deux PR** : la première ajoute la nouvelle colonne et migre les données, la seconde retire l'ancienne une fois fusionné et déployé le code qui la lisait.
5. **Une migration générée se relit** avant d'être commitée (`alembic revision --autogenerate` se trompe sur les renommages, les types et les valeurs par défaut).
6. **Alembic ignore tous les schémas autres que `public`** (`include_name` dans [`alembic/env.py`](manssu_backend-main/alembic/env.py)) : `bureau`, `tresorerie` et ceux de Supabase (`auth`, `storage`, `extensions`, `realtime`…). Sans ce filtre, un autogenerate proposerait de supprimer leurs tables.
7. **Évolution qui touche les deux dépôts : EM d'abord, puis EB**, en dev comme en prod (la migration EB a des clés étrangères vers `public`).

### Appliquer en dev

L'auteur applique sa migration sur la base de dev **après la fusion de sa PR dans `develop`**, pas avant (la base de dev reflète `develop`).

```bash
cd manssu_backend-main && source .venv/bin/activate
git switch develop && git pull

# 1. Vérifier que la config vise bien la base de dev (le mot de passe est masqué)
python -c "from sqlalchemy.engine import make_url; from app.core.config import settings; print(make_url(settings.DATABASE_URL).render_as_string(hide_password=True))"
#    → l'utilisateur doit être postgres.jntenxczjjdrvcbwpylh (projet de dev)

# 2. Noter la révision de départ, puis appliquer
alembic current
alembic upgrade head

# 3. Vérifier
alembic current      # doit afficher la même révision que « alembic heads », suivie de (head)
alembic check        # doit afficher « No new upgrade operations detected. »
```

**En cas d'échec :**

- Sur PostgreSQL, Alembic applique la migration dans une transaction : en cas d'erreur, tout est annulé et la base reste à la révision de départ. Le vérifier avec `alembic current`.
- Lire l'erreur. Le plus souvent, ce sont des données existantes qui violent une nouvelle contrainte, ou un objet qui existe déjà.
- **Ne pas** modifier la migration fusionnée, **ne pas** corriger la base à la main, **ne pas** lancer `alembic stamp` pour faire croire qu'elle est passée.
- Corriger dans une nouvelle PR (nouvelle migration, ou nettoyage des données par une migration), prévenir Wilfried, puis recommencer.
- `alembic upgrade` signale plusieurs heads : deux PR ont créé des révisions en parallèle. Créer une révision de fusion (`alembic merge heads -m "merge"`) dans une PR.
- Pour une évolution sur les deux dépôts, la migration EB n'est appliquée qu'une fois celle de l'EM passée.

### Production

Les migrations de production sont appliquées **uniquement par Wilfried, le jour de la mise en production**, à la fusion de `develop` dans `main`. **Aucun développeur n'applique de migration en prod.**

1. Sauvegarde de la base de production (`pg_dump`, conservée hors de Supabase).
2. Répétition complète sur une copie jetable restaurée depuis cette sauvegarde : migration EM, puis migration EB, puis scripts de reprise des données ([`docs/schema-workspace/` §7](docs/schema-workspace/README.md)), puis contrôles.
3. Même séquence sur la production, puis `alembic current` et `alembic check`.

### Garde-fou contre la production

[`alembic/env.py`](manssu_backend-main/alembic/env.py) refuse, avant même de se connecter, toute commande qui écrit dans la base (`upgrade`, `downgrade`, `stamp`, ou un appel d'Alembic depuis Python) quand l'hôte ou l'utilisateur de connexion contient la référence du projet de production (`rbfjefhqlmujqxcogufu`). Les commandes en lecture seule (`current`, `check`, `history`, `heads`, `revision`) restent possibles.

Le refus ne se lève qu'avec la variable `ALLOW_PROD_MIGRATION=oui`, **réservée à Wilfried le jour de la mise en production** :

```bash
ALLOW_PROD_MIGRATION=oui alembic upgrade head
```

Ce garde-fou rattrape une erreur, il ne remplace pas la règle : le `.env` d'un développeur ne contient jamais les identifiants de production. Code : [`app/core/migration_guard.py`](manssu_backend-main/app/core/migration_guard.py), tests : [`tests/test_migration_guard.py`](manssu_backend-main/tests/test_migration_guard.py).

---

## Git, CI et déploiement

**Avant de contribuer, lire [`CONTRIBUTING.md`](CONTRIBUTING.md)** : nommage des branches, format des commits, pull requests, CI, format des routes et des erreurs d'API.

Modèle de branches : `main` (protégée, production) / `develop` (intégration de la v2, cible de toutes les PR) / `front` (travail frontend v1) / `back` (travail backend v1). Protection de `main`, checks CI, hooks Husky et déploiement : [`docs/WORKFLOWS.md`](docs/WORKFLOWS.md).

- `main` exige une **pull request** pour merger (pas de push direct, y compris admins) et les checks CI `frontend` + `backend` au vert
- Chaque push (branche ou PR) déclenche la CI : lint + format + build côté frontend ; compilation, migrations sur base vide et `pytest` côté backend ; recherche de secrets (gitleaks) et contrôle des messages de commit (pas de `Co-Authored-By`)
- Un merge dans `main` déclenche le déploiement automatique des deux projets Vercel

---

## Documentation complète

| Document                                                                       | Description                              |
| ---------------------------------------------------------------------------------- | -------------------------------------------- |
| [CONTRIBUTING.md](CONTRIBUTING.md)                                                 | Conventions : branches, commits, PR, CI, routes et erreurs d'API, nommage |
| [docs/WORKFLOWS.md](docs/WORKFLOWS.md)                                             | Protection de `main`, checks CI, hooks Husky, déploiement |
| [docs/schema-workspace/](docs/schema-workspace/README.md)                          | Schéma de données commun EM / EB           |
| [manssu_backend-main/docs/](manssu_backend-main/docs/)                             | Guides API détaillés par domaine (auth, sessions, thèmes, ressources, sondages, questionnaires, commissions, bibliothèque, locations, invitations, templates d'activité, restrictions invités) |
| [manssu_frontend-main/PROJECT_OVERVIEW.md](manssu_frontend-main/PROJECT_OVERVIEW.md) | Vue d'ensemble frontend                    |

Environnement de dev : https://dev.membre.manssuetude.com
