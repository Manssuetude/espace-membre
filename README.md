# Espace Membre Manssuétude

> Plateforme des membres de l'association Manssuétude — mono-repo API + SPA.

## Espace Membre v2

L'Espace Membre (EM) devient l'application des **membres et des invités** de Manssuétude Workspace : il affiche ce que le Bureau a préparé et enregistre ce que fait le membre. Toute l'administration part dans l'**Espace Bureau** ([dépôt `Espace-Bureau`](https://github.com/Manssuetude/Espace-Bureau)) au fil du lot 1. L'admin actuel de l'EM reste en place jusqu'à EM-026, mais on n'y ajoute plus rien. Les deux applications partagent une base Supabase : le schéma `public` appartient à l'EM, `bureau` et `tresorerie` à l'EB.

À lire, dans cet ordre :

1. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) : rôle de l'EM, schéma d'ensemble, environnements, propriété des données, qui écrit quoi, connexion et rôles, où ajouter du code ;
2. le guide du développeur de Bertha : **à compléter** (lien à venir) ; <!-- TODO EM-005 : ajouter le lien du guide de Bertha quand il sera dans le Drive -->
3. [`CONTRIBUTING.md`](CONTRIBUTING.md) : branches, commits, PR, CI, format des routes et des erreurs ;
4. le [backlog](https://docs.google.com/spreadsheets/d/1Tetfd3cV0ZIY6Fl_vH0OW929VuKNFaqWArpgcHeF3aI/edit), seul outil de suivi des tâches.

> **TODO :** lien du guide du développeur de Bertha à ajouter.

---

## Vision

Manssuétude est une association intellectuelle française. L'**espace membre** est l'outil interne où les adhérents gèrent leur profil, s'inscrivent aux sessions, proposent et consultent des thèmes de débat, accèdent aux ressources et à la bibliothèque, répondent aux sondages et questionnaires, et participent aux commissions/groupes de travail. **Aujourd'hui (v1)**, les administrateurs y pilotent aussi l'ensemble (membres, invitations, contenus, statistiques) ; **en v2**, cette administration passe dans l'Espace Bureau (voir [ARCHITECTURE.md](docs/ARCHITECTURE.md)).

C'est un projet **hobby / budget zéro** : toute l'infrastructure (hébergement, base de données, stockage, e-mail) tourne sur des offres gratuites ou à très faible coût.

---

## Structure du repo

Mono-repo Git contenant **deux applications indépendantes**, déployées séparément :

```
espace_membre/
├── api/                      API REST FastAPI (Python)
├── web/                      SPA React + TypeScript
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
| Authentification      | OTP e-mail (code à 6 chiffres, expiration 10 min) → JWT (`HS256`, 7 jours) lié à une session révocable (EM-008) |
| Stockage fichiers     | Cloudflare R2 (compatible S3)                                                  |
| Emails transactionnels| [Resend](https://resend.com) (API HTTP)                                       |
| Hébergement           | Vercel — 2 projets serverless séparés (root directory par app)                |
| CI                    | GitHub Actions (`.github/workflows/ci.yml`)                                   |
| Qualité frontend      | ESLint (0 warning toléré), Prettier, Husky (pre-commit/pre-push)              |

### Domaines de production

| App      | Domaine                                          |
| --------- | --------------------------------------------------- |
| Backend   | `https://apis.manssuetude.com`                      |
| Frontend  | `https://membres.manssuetude.com` (`membre.manssuetude.com` y redirige) |

---

## Architecture

### Backend (`api/`) — couches à dépendances descendantes

```
API Route (app/api/v1/<domaine>.py)
  → Dependencies (app/dependencies.py)     ← get_current_user / _admin / _super_admin
  → Schema (app/schemas/<domaine>.py)      ← validation & sérialisation Pydantic
  → Service (app/services/<domaine>_service.py)  ← logique métier, seule couche orchestrant plusieurs models
      → Model (app/models/<entité>.py)     ← SQLAlchemy ORM
          → Database (app/database.py)     ← session PostgreSQL
```

`app/core/` regroupe la config (`config.py`, settings Pydantic), la sécurité (JWT/hash), le cache et les exceptions custom. `app/main.py` monte l'app FastAPI, le middleware CORS (avec support réseau local en dev) et les routeurs.

### Frontend (`web/`) — SPA par rôle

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

- Auth sans mot de passe : OTP envoyé par e-mail (Resend), échangé contre un JWT valable 7 jours au plus et lié à une session (`public.member_sessions`, une par appareil) : la déconnexion la révoque, 24 h sans activité la terminent (EM-008)
- Seuls les comptes `status == "active"` sont authentifiés ; pas d'accès admin par défaut
- **Aujourd'hui (v1)** : rôles hiérarchiques sur `User.role` : `super_admin` > `admin` > membre, plus `guest` pour les invités
- **Cible v2** : `User.role` vaut `guest` ou `member` ; les droits d'administration viennent des rôles de l'Espace Bureau. Détails : [ARCHITECTURE.md § 5](docs/ARCHITECTURE.md#5-connexion-et-rôles)

---

## Installation locale (de zéro)

Pour un nouveau développeur, sur macOS ou Linux. Compter une heure, valeurs comprises.
**Demande les valeurs à Wilfried** : identifiants de la base de dev, clés Resend et R2, accès
GitHub. Elles ne s'écrivent jamais dans le code, dans le chat ni dans un fichier suivi par git.

### 0. Prérequis

| Outil | Version | Pour quoi |
| --- | --- | --- |
| Git | récent | le dépôt |
| Python | **3.12** (comme la CI) | l'API |
| Node.js et npm | **22** (comme la CI) | l'app web |
| PostgreSQL et `psql` | **16** (comme la CI) | les tests de l'API (base locale jetable) |

Sur macOS : `brew install python@3.12 node@22 postgresql@16`, puis `brew services start postgresql@16`.

### 1. Récupérer le code

```bash
git clone https://github.com/Manssuetude/espace-membre.git
cd espace-membre
git switch develop          # on part toujours de develop (CONTRIBUTING, section 1)
```

### 2. API (`api/`)

```bash
cd api
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # puis remplir : demande les valeurs à Wilfried
uvicorn app.main:app --reload
```

- Le `.env` pointe sur la **base Supabase de dev** avec le rôle `em_api` (`DATABASE_URL`),
  jamais sur la production : l'API refuse de démarrer sinon (EM-065).
- Vérifier : `curl http://localhost:8000/api/v1/health` répond 200. Swagger sur `/docs`.
- Ne lance pas `alembic upgrade` sur la base de dev : les migrations sont appliquées par
  Wilfried (section [Migrations](#migrations)).

### 3. App web (`web/`)

```bash
cd web
npm install                 # installe aussi les hooks git (husky : Prettier au commit)
cp .env.example .env        # VITE_BACKEND_URL=http://127.0.0.1:8000
npm run dev
```

L'app est sur `http://localhost:5173`. Les deux services ensemble, comme sur Vercel :
[Lancer les deux services en local comme sur Vercel](#lancer-les-deux-services-en-local-comme-sur-vercel).

### 4. Se connecter

Connexion par code à 6 chiffres envoyé par mail. En dev, seuls les domaines de
`EMAIL_ALLOWED_DOMAINS` reçoivent un mail : demande à Wilfried un compte de test sur la base de
dev (un compte membre et un compte invité suffisent pour la plupart des tâches).

### 5. Tests

Les tests de l'API tournent sur une base Postgres **locale et jetable**, jamais sur la base de
dev. Ils créent leurs propres données.

```bash
# Une fois : la base des tests, et une base locale migrée pour em_api et alembic check
createdb manssu_test
createdb manssu_local

# Tests de l'API, en propriétaire (dans api/, venv activé)
pytest -q

# La même suite connectée en em_api, comme la CI (EM-065) : une base migrée qui a le rôle
DATABASE_URL= ENVIRONMENT=development LOCAL_DB_USER=$USER LOCAL_DB_NAME=manssu_local alembic upgrade head
psql -d manssu_local -c "ALTER ROLE em_api WITH PASSWORD 'em-api-local'"
createdb manssu_test_em_api
TEST_DATABASE_URL=postgresql://localhost/manssu_test_em_api \
TEST_APP_DATABASE_URL=postgresql://em_api:em-api-local@localhost/manssu_test_em_api pytest -q

# Rien à générer dans les migrations, et les droits d'em_api
DATABASE_URL= ENVIRONMENT=development LOCAL_DB_USER=$USER LOCAL_DB_NAME=manssu_local alembic check
psql -d manssu_local -v ON_ERROR_STOP=1 -f tests/sql/role_em_api_test.sql

# App web (dans web/)
npm run lint && npm test && npm run format:check && npm run build
```

`DATABASE_URL=` vide sur la ligne de commande fait viser la base locale (`LOCAL_DB_*`) au lieu
de la base de dev du `.env` ; `LOCAL_DB_USER=$USER` sert avec un Postgres installé par Homebrew
(son rôle est ton utilisateur système, pas `postgres`). La CI (`.github/workflows/ci.yml`)
lance les mêmes étapes sur chaque PR.

### 6. Données de test

- **En local**, l'app tourne sur la **base de dev partagée** : une copie anonymisée de la prod
  (comptes « Membre 024 » en `@exemple.test`), complétée par le script de données fictives de
  l'EB (COM-006, dépôt `Espace-Bureau`, `api/app/cli/seed_dev_data.py`). Rien à créer de ton côté.
- **Dans les tests**, uniquement des données fictives créées par les fixtures
  (`tests/conftest.py` : Toto, Titi, adresses `@example.com`).
- **Aucune donnée réelle de membre** dans les tests, les fixtures, les exemples, les docs ni les
  captures (CLAUDE.md, « Règles v2 »).

### Clone d'avant le renommage des dossiers

Depuis EM-066, `manssu_backend-main/` s'appelle `api/` et `manssu_frontend-main/` s'appelle `web/`.
Sur un clone qui existait avant, après `git pull`, lancer une fois depuis la racine du dépôt :

```bash
rm -rf api/.venv && python3.12 -m venv api/.venv           # le venv contient l'ancien chemin : le recréer en Python 3.12
api/.venv/bin/pip install -r api/requirements.txt         # réinstaller les dépendances
(cd web && npm run prepare)                                # core.hooksPath pointe alors vers web/.husky/_
```

---

## Variables d'environnement

Liste complète et commentée dans [`api/.env.example`](api/.env.example) et
[`web/.env.example`](web/.env.example), sans valeurs : **demande les valeurs à Wilfried**.
Valeurs du projet Vercel de dev : [Environnements](#variables-denvironnement-du-projet-espace-membre-preview-branche-develop).

- Aucun `.env` réel n'est commité (gitignoré dans les deux apps).
- **Le `.env` local d'un développeur pointe toujours sur la base de dev, jamais sur la
  production.** Les identifiants de production ne se trouvent que dans les variables des projets
  Vercel et dans Bitwarden : ils ne sont jamais copiés sur un poste de dev. Un garde-fou refuse
  en plus toute migration Alembic qui viserait la prod (voir [Migrations](#migrations)).
- Une variable inconnue de `app/core/config.py` dans `api/.env` fait échouer le démarrage de
  l'API et des tests : n'y ajouter que les clés de `api/.env.example`.

---

## Environnements

| | Dev | Prod (v1, jusqu'à la mise en production) |
|---|---|---|
| Branche | `develop` | `main` |
| Projet Vercel | `espace-membre`, un seul projet en mode Services (EM-066, [décision 0001](docs/decisions/0001-un-projet-vercel-services.md)) | deux projets : `espace-membre-front` (front, `web/`) et `espace-membre-back` (API, `api/`) |
| Adresse | `https://dev.membre.manssuetude.com` (adresse Vercel : `https://espace-membre-dev.vercel.app`), API sous `/api` | `https://membres.manssuetude.com` et `https://apis.manssuetude.com` |
| Base | `manssuetude-dev`, rôle `em_api` par le transaction pooler (6543) | `espace-membre`, rôle `postgres` (v1) |

Le [`vercel.json`](vercel.json) de la racine décrit le projet Services : service `web` (Vite) et
service `api` (FastAPI), région `dub1`, cron `GET /api/v1/awards/cron/tick`. Tout ce qui commence
par `/api` va à l'API, le reste au front. `api/vercel.json` et `web/vercel.json` ne servent
qu'aux deux projets v1 : ne pas les supprimer avant la mise en production.

**Repli SPA : la règle est dans le service `web`, pas à la racine.** Les règles `rewrites` de la
racine ne font que choisir le service : `/api/(.*)` vers `api` en premier, puis `/(.*)` vers
`web`. Le repli vers `index.html` est dans `services.web.rewrites` : toute adresse sans
extension (`/auth/login`, `/sessions/42`, `/invitation/<code>`) sert `index.html`, et React Router
affiche la page. Une adresse avec extension n'est jamais réécrite : un fichier présent est servi
tel quel, un fichier absent (`/assets/inexistant.js`) renvoie un vrai 404, pas du HTML. Ne pas
remettre le repli à la racine : en mode Services, une destination `{ "service": "web", "path":
"/index.html" }` ne sert pas `index.html`, et toute adresse ouverte directement (rechargement,
lien d'un mail, QR code) donnait la 404 de Vercel. `tests/test_vercel_services.py` vérifie ces
règles ; la vérification sur un déploiement est à l'étape 8 ci-dessous.

**En-têtes de sécurité (EM-008).** L'API les pose elle-même sur chaque réponse
([`api/app/core/security_headers.py`](api/app/core/security_headers.py)) ; le front les reçoit du
bloc `headers` du `vercel.json` (tout sauf `/api/...`) : `Strict-Transport-Security`,
`X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`,
`X-Frame-Options: DENY`, `Permissions-Policy`. La CSP du front est pour l'instant en
**`Content-Security-Policy-Report-Only`** : elle ne bloque rien, les violations s'affichent dans la
console du navigateur. Sources autorisées : Google Places (`maps.googleapis.com`, `*.gstatic.com`),
Plotly (`cdn.plot.ly`), Google Fonts, Font Awesome (`cdnjs.cloudflare.com`), avatars
(`storage.googleapis.com`), fichiers R2 (`*.r2.cloudflarestorage.com`, `*.r2.dev`), Vercel Analytics
et la barre d'outils Vercel des Preview (`vercel.live`). Avant de la passer en bloquante, parcourir
l'app sur la dev et vérifier qu'aucune violation ne reste dans la console.

**Jamais d'`ignoreCommand` dans `vercel.json`**, ni à la racine ni dans un service. Dans l'EB, il
a fait sauter l'installation des dépendances de l'API (« No module named 'fastapi' »). L'Ignored
Build Step se règle dans le tableau de bord (étape 5 ci-dessous). Un test le vérifie
(`api/tests/test_vercel_services.py`).

### Déployer la dev (Deploy Hook)

La limite de Vercel est de 100 déploiements par jour pour tout le compte. Le `vercel.json` ne
déploie donc plus aucune branche à chaque push, sauf `main` :
`"git": { "deploymentEnabled": { "**": false, "develop": false, "main": true } }`.

**Déployer la dev : mettre `[deploy]` dans le titre de la PR fusionnée dans `develop`, ou
`gh workflow run deploy-dev.yml --ref develop`**, puis `gh run watch` pour le suivre. Le workflow
[`deploy-dev.yml`](.github/workflows/deploy-dev.yml) fait un `POST` sur le Deploy Hook de
`develop`. Il tourne à chaque push sur `develop`, mais n'appelle le hook que si le message du
commit contient `[deploy]` : le commit de fusion d'une PR reprend son titre. Lancé à la main
(`workflow_dispatch`), il appelle toujours le hook.
L'URL du hook est un secret, qui ne s'affiche jamais. Si le secret manque, le workflow échoue avec
un message clair.

Mise en place, une fois :

1. Vercel, projet `espace-membre` > Settings > Git > **Deploy Hooks** > nom `develop`, branche
   `develop` > Create Hook. Celui qui connaît l'URL peut déployer : elle va dans **Bitwarden**
   (entrée « EM dev · Deploy Hook ») et nulle part ailleurs.
2. GitHub, dépôt > Settings > Secrets and variables > Actions > New repository secret :
   **`VERCEL_DEPLOY_HOOK_DEV`** = l'URL du hook. Jamais dans le code, ni dans un fichier du dépôt,
   ni dans `api/.env` (`api/app/core/config.py` refuse toute variable inconnue de son `.env`, et
   l'API ne démarrerait plus).

**Règle :** seule la PR de fin de série (`serie/<nom>` vers `develop`) porte `[deploy]` dans son
titre. À la main, seulement à la demande de Wilfried. Jamais après chaque PR de tâche. Voir
[CONTRIBUTING.md](CONTRIBUTING.md) pour les branches de série. Après le déploiement, faire les
vérifications de l'étape 8 ci-dessous.

### Variables d'environnement du projet `espace-membre` (Preview, branche `develop`)

Toutes les variables que l'API (`api/app/core/config.py`) et le front (`import.meta.env`) lisent.
Pour chacune : environnement **Preview** seulement, champ branche = `develop`. Les valeurs
secrètes sont dans **Bitwarden**, entrée « EM dev ». Les variables de **production** ne sont
saisies que **le jour de la mise en production** : rien avant.

**API, à saisir :**

| Variable | Valeur en Preview (`develop`) | Sensitive |
|---|---|---|
| `ENVIRONMENT` | `development` | non |
| `DATABASE_URL` | `postgresql://em_api.jntenxczjjdrvcbwpylh:<mot de passe>@aws-0-eu-central-1.pooler.supabase.com:6543/postgres` (Bitwarden, « EM dev · em_api »). L'URL d'**`em_api`**, jamais celle d'`eb_api` (le rôle de l'Espace Bureau) ni de `postgres` : l'API refuserait de démarrer | **oui** |
| `SECRET_KEY` | générée (`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`), **propre à la dev** | **oui** |
| `CRON_SECRET` | générée de la même façon | **oui** |
| `RESEND_API_KEY` | clé du compte Resend de dev | **oui** |
| `RESEND_FROM_EMAIL` | adresse d'envoi vérifiée dans le compte Resend de dev | non |
| `RESEND_FROM_NAME` | `Manssuétude` | non |
| `EMAIL_ALLOWED_DOMAINS` | `manssuetude.com,resend.dev` : seuls ces domaines reçoivent les mails (groupés ou individuels, OTP compris). Une autre adresse est ignorée et journalisée masquée, sans erreur. Correspondance exacte du domaine (`mail.manssuetude.com` n'en fait pas partie). Jamais lue en production (`ENVIRONMENT=production`), même si elle y est définie ; vide = pas de filtre | non |
| `AWARDS_CRON_EMAILS_ENABLED` | à ne pas définir (faux par défaut) : les mails automatiques des Awards (annonces des phases, rappel J-1) ne partent plus du cron de l'EM, l'Espace Bureau gère le calendrier (EB-036). Le cron continue de purger les sessions terminées | non |
| `FRONTEND_BASE_URL` | `https://dev.membre.manssuetude.com` | non |
| `R2_ACCESS_KEY_ID` | clé du bucket de dev | **oui** |
| `R2_SECRET_ACCESS_KEY` | secret du bucket de dev | **oui** |
| `R2_ENDPOINT_URL` | `https://<compte>.eu.r2.cloudflarestorage.com` : le bucket de dev est en juridiction **EU**, d'où le `.eu` (sans lui, R2 ne trouve pas le bucket) | non |
| `R2_BUCKET_NAME` | `espace-membre-dev` (bucket de dev) | non |
| `R2_PUBLIC_BASE_URL` | peut rester **vide** : les fichiers sont servis par des liens signés | non |
| `CORS_ALLOW_LOCAL_NETWORK` | `false` (front et API sur la même adresse : CORS inutile) | non |

`SECRET_KEY` est obligatoire sur Vercel : sans elle, chaque instance de l'API en tire une au
hasard, et les sessions comme les codes de connexion ne marchent plus d'une instance à l'autre.
Elle est **différente pour chaque environnement** (poste local, dev, prod).

**API, à ne pas saisir :**

| Variable | Pourquoi |
|---|---|
| `DB_USER`, `DB_PASSWORD`, `SUPABASE_HOST`, `DB_PORT`, `DB_NAME`, `LOCAL_DB_*` | remplacées par `DATABASE_URL` |
| `CORS_ORIGINS` | même adresse pour le front et l'API ; la valeur par défaut suffit |
| `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `OTP_EXPIRY_MINUTES`, `OTP_LENGTH` | valeurs par défaut (`HS256`, 7 jours, 10 min, 6 chiffres) |
| `SESSION_IDLE_TIMEOUT_MINUTES`, `SESSION_TOUCH_INTERVAL_MINUTES`, `SESSION_RETENTION_DAYS` | valeurs par défaut (24 h sans activité, `last_seen_at` toutes les 5 min, purge après 30 jours ; EM-008) |
| `USE_R2`, `MAX_UPLOAD_SIZE`, `R2_SIGNED_URL_EXPIRATION` | valeurs par défaut (`True`, 10 Mo, 1 h) |
| `MAILERSEND_*`, `CLOUDFLARE_TOKEN_VALUE`, `UPLOAD_DIR`, `GOOGLE_PLACES_API_KEY` | déclarées dans la config mais lues par aucun code |
| `VERCEL` | posée par Vercel lui-même (coupe l'écriture des journaux dans `logs/`) |

**Front** (lues au **build** : redéployer après un changement) :

| Variable | Valeur en Preview (`develop`) | Sensitive |
|---|---|---|
| `VITE_BACKEND_URL` | **ne pas saisir** : vide, les appels restent en relatif (`/api/...`). Local seulement | — |
| `VITE_SHOW_DEV_PAGES` | `true` en **Preview seulement**, jamais en Production : affiche les pages de développement (`/dev/composants`, EM-010) sur la dev en ligne | non |

`VITE_SHOW_DEV_PAGES` ne doit **jamais** être posée en Production : sans elle, ces pages ne sont même pas dans le build. En local (`npm run dev`), elles sont toujours visibles.

`VITE_REACT_GOOGLE_PLACES_API_KEY` (et ses anciens noms `REACT_GOOGLE_PLACES_API_KEY`,
`VITE_GOOGLE_PLACES_API_KEY`) n'est plus lue : l'autocomplétion d'adresses servait à l'écran de
création de séance, retiré avec EM-026 (les salles se gèrent dans l'EB). Ne pas la saisir, et la
retirer du projet Vercel si elle y est. Ne jamais mettre de secret dans une variable `VITE_*`.

### Créer le projet `espace-membre` (une fois, par Wilfried)

Prérequis, déjà faits : migration `27ec4af28567` appliquée en dev et mot de passe d'`em_api` posé
(section « Rôle de connexion de l'API : `em_api` »). Ne pas toucher aux deux projets v1.

1. **Vercel**, équipe Manssuétude : Add New > Project > importer `Manssuetude/espace-membre`.
   Nom : `espace-membre` (adresse Vercel `https://espace-membre-dev.vercel.app`). Les deux
   projets v1 s'appellent `espace-membre-front` (front) et `espace-membre-back` (API) : ne pas
   les toucher.
2. **Root Directory** : la racine du dépôt (`./`), pas `web` ni `api`. **Framework Preset** :
   **Services**, à choisir dans la liste si Vercel ne le détecte pas. Aucune commande de build à
   saisir : chaque service a les siennes.
3. **Environment Variables**, avant le premier déploiement : le tableau ci-dessus (Preview,
   branche `develop`).
4. Settings > Git > **Production Branch** : `main`. Tant que `develop` n'est pas fusionnée dans
   `main`, un build de `main` sur ce projet échoue (pas de `vercel.json` à la racine) : c'est
   attendu, aucun domaine n'y est attaché.
5. Settings > Git > **Ignored Build Step** > Behavior « Custom », commande :

   ```bash
   [ "$VERCEL_GIT_COMMIT_REF" != "develop" ] && [ "$VERCEL_GIT_COMMIT_REF" != "main" ]
   ```

   Elle répond « construire » (code 1) pour `develop` et `main`, « ignorer » (code 0) pour toute
   autre branche. À vérifier au prochain push d'une branche de travail : son déploiement apparaît
   « Canceled » dans Deployments.
6. Settings > **Deployment Protection** > Vercel Authentication : **désactivé**. Sinon l'adresse de
   dev demande une connexion Vercel, et `/api/v1/health` ne répond pas.
7. Deployments > dernier déploiement de `develop` > **Redeploy**, ou le workflow `deploy-dev.yml` (voir « Déployer la dev » ci-dessous). Un push sur `develop` ne déploie plus.

   **Pour mettre à jour la dev** (après un changement de variable, par exemple) : redéployer le
   **déploiement le plus récent de `develop`**, celui du dernier commit, en haut de la liste
   Deployments filtrée sur `develop`. Jamais un déploiement « Redeploy of … » plus ancien, ni le
   bouton d'une notification (e-mail, Slack, GitHub) : ils reconstruisent un ancien commit, et
   la dev revient en arrière sans que rien ne le signale.
8. **Vérifier**, d'abord sur l'adresse `*.vercel.app` du déploiement, puis sur
   `dev.membre.manssuetude.com` une fois le domaine branché :

   ```bash
   curl -s https://<adresse>/api/v1/health
   # attendu : {"status":"ok","database":"ok"}
   curl -sI https://<adresse>/api/v1/health | grep -i x-vercel-id
   # attendu : la valeur contient ::dub1::
   ```

   - Repli SPA, adresses ouvertes directement, sans passer par la racine :

     ```bash
     for p in /auth/login /sessions/42 /invitation/AbC123 /une/adresse/inconnue; do
       curl -s -o /dev/null -w "$p %{http_code} %{content_type}\n" https://<adresse>$p
     done
     # attendu : 200 text/html pour chacune (l'application s'affiche, pas la 404 de Vercel)
     curl -s -o /dev/null -w "%{http_code} %{content_type}\n" https://<adresse>/assets/inexistant.js
     # attendu : 404, et pas text/html
     ```
   - Fichier réel : `curl -sI https://<adresse>/logo.png` renvoie `content-type: image/png`, pas
     du HTML.
   - Connexion : la page `/auth/login` s'affiche, et une demande de code répond « Si cette adresse
     est enregistrée, un code vous a été envoyé. »

**Pour Bertha (domaine et DNS)** : `dev.membre.manssuetude.com` doit pointer vers le nouveau
projet `espace-membre`, **à la place de l'ancien projet de dev**.

1. Vercel, ancien projet de dev : Settings > Domains > retirer `dev.membre.manssuetude.com`.
2. Projet `espace-membre` : Settings > Domains > Add > `dev.membre.manssuetude.com`,
   environnement **Preview**, branche `develop`. Noter l'enregistrement DNS affiché.
3. Chez l'hébergeur DNS de `manssuetude.com` : `CNAME` `dev.membre` vers la valeur affichée par
   Vercel (la recopier exactement). Attendre « Valid Configuration » : le certificat HTTPS se crée
   tout seul.
4. L'ancienne adresse d'API de dev (`api-dev.manssuetude.com`) ne sert plus : l'API de dev est
   sous `https://dev.membre.manssuetude.com/api`. Ne rien changer pour les domaines de prod.

**En cas d'échec de `/api/v1/health`**, lire les logs du projet (filtre sur le service `api`) :

- `ModuleNotFoundError` (par exemple `No module named 'fastapi'`) : dépendances non installées.
  Vérifier qu'aucun `ignoreCommand` n'est revenu dans `vercel.json`, et que `api/requirements.txt`
  est lu (l'EM n'a pas de `pyproject.toml`).
- `Démarrage refusé` (`DatabaseUrlRefused`) : `DATABASE_URL` vise la prod, ou se connecte avec
  un autre rôle qu'`em_api` (`postgres`, ou `eb_api`, le rôle de l'Espace Bureau).
- `permission denied for table …` : l'API tourne avec un rôle qui n'a pas les droits de l'EM.
  Vérifier que `DATABASE_URL` est bien celle d'`em_api`.
- `health: database unreachable (OperationalError)` : mot de passe, hôte ou port faux. Vérifier
  le port 6543 et l'utilisateur `em_api.jntenxczjjdrvcbwpylh`.
- Code 401 ou page de connexion Vercel : la protection des déploiements est encore active
  (étape 6).
- Page HTML au lieu du JSON : le projet n'est pas en Framework **Services** (étape 2).

### Lancer les deux services en local comme sur Vercel

Facultatif : `npm run dev` et `uvicorn` suffisent au quotidien. Pour tester le routage de
`vercel.json`, avec la CLI Vercel et Python **3.12** (`api/.venv`, voir « Installation rapide ») :

```bash
source api/.venv/bin/activate
vercel dev --local      # http://localhost:3000 et http://localhost:3000/api/v1/health
```

`vercel dev --local` lit `api/.env` et `web/.env` sans compte ni lien au projet. Laisser
`VITE_BACKEND_URL` vide : les appels restent sur la même adresse. Avec `DATABASE_URL` en
`development`, l'API refuse de démarrer avec `postgres` : utiliser `em_api` (base locale ou dev).

---

## Mails suspendus

**À rebrancher avec COM-014** (garde-fou de quota commun, `public.reserve_emails`, COM-013).
L'offre gratuite de Resend s'arrête à 100 mails par jour, codes de connexion compris : ces mails
groupés ne partent plus de l'EM.

| Mail | À qui | Pourquoi il ne part plus |
| --- | --- | --- |
| Rappel des avis après une séance | Présents sans avis | Route `remind-ratings` retirée avec l'admin des séances (EM-026, #92) |
| Relance d'un sondage | Membres sans réponse | Route `polls/{id}/remind` retirée avec l'admin des sondages (EM-026, #92) |
| Awards : résultats publiés | Membres actifs | Retiré avec la publication de l'admin des Awards (EM-026) : à envoyer depuis l'EB |
| Thèmes : fenêtre de propositions ouverte | Membres actifs | Retiré avec l'admin des thèmes (EM-026) : à envoyer depuis l'EB |
| Thèmes : fenêtre de propositions fermée | Membres actifs | Retiré avec l'admin des thèmes (EM-026) : à envoyer depuis l'EB |
| Thèmes : vote de thèmes créé | Membres actifs | Retiré avec l'admin des thèmes (EM-026) : à envoyer depuis l'EB |
| Nouveau questionnaire | Membres actifs | Retiré avec la publication de l'admin des questionnaires (EM-026) : à envoyer depuis l'EB |
| Nouvelle demande d'invitation | Admins v1 | Retiré avec l'admin des demandes (EM-026) : le Bureau voit les demandes dans l'EB (EB-112), à notifier depuis l'EB si besoin |

Les autres mails automatiques des Awards (annonces des phases, rappel J-1) sont coupés par
`AWARDS_CRON_EMAILS_ENABLED` (faux par défaut, EM-024). Côté EB, la liste est dans son README,
« Mails suspendus ». Une fois COM-014 en place, rebrancher chaque ligne dans l'app qui en a la
charge, puis la retirer d'ici.

## Scripts utiles

**Backend** (`api/`)

| Commande                                    | Description                |
| --------------------------------------------- | ----------------------------- |
| `uvicorn app.main:app --reload`               | Lance l'API en local          |
| `alembic revision --autogenerate -m "msg"`    | Génère une migration         |
| `alembic upgrade head`                        | Applique les migrations      |
| `pytest`                                      | Lance les tests               |

**Frontend** (`web/`)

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
6. **Alembic ignore tous les schémas autres que `public`** (`include_name` dans [`alembic/env.py`](api/alembic/env.py)) : `bureau`, `tresorerie` et ceux de Supabase (`auth`, `storage`, `extensions`, `realtime`…). Sans ce filtre, un autogenerate proposerait de supprimer leurs tables.
7. **Évolution qui touche les deux dépôts : EM d'abord, puis EB**, en dev comme en prod (la migration EB a des clés étrangères vers `public`).
8. **Toute nouvelle table de `public` active la RLS dans sa migration** : `op.execute("ALTER TABLE public.<table> ENABLE ROW LEVEL SECURITY")`, juste après sa création. Sans règle (policy) : l'API se connecte en propriétaire des tables et n'est pas concernée, et l'API PostgREST de Supabase est refusée par défaut. La CI échoue si une table de `public` n'a pas la RLS après `alembic upgrade head` sur une base vide.

9. **Une migration qui crée une table de `public` donne ses droits à `em_api` dans la même migration**, selon [`qui_ecrit_quoi.csv`](docs/schema-workspace/qui_ecrit_quoi.csv) : `SELECT, INSERT, UPDATE` si l'EM l'écrit, `SELECT` s'il la lit seulement, `DELETE` seulement si le code supprime des lignes. Sans ça, l'API ne voit pas la table. [`tests/sql/role_em_api_test.sql`](api/tests/sql/role_em_api_test.sql) échoue en CI si une table de `public` n'a pas au moins `SELECT` pour `em_api`. Si l'EB utilise la table, sa migration donne aussi les droits à `eb_api`.

### Appliquer en dev

L'auteur applique sa migration sur la base de dev **après la fusion de sa PR dans `develop`**, pas avant (la base de dev reflète `develop`).

```bash
cd api && source .venv/bin/activate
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

### Rôle de connexion de l'API : `em_api` (EM-065)

L'API ne se connecte plus avec `postgres` mais avec **`em_api`**, créé par la migration [`27ec4af28567`](api/alembic/versions/27ec4af28567_role_em_api.py) :

- `login bypassrls`, sans superutilisateur, `createrole` ni `createdb` ; 20 connexions au plus ; `statement_timeout` de 15 s ;
- droits du tableau [`qui_ecrit_quoi.csv`](docs/schema-workspace/qui_ecrit_quoi.csv), table par table : `SELECT, INSERT, UPDATE` sur ce que l'EM écrit, `SELECT` sur ce qu'il lit seulement ; `DELETE` seulement là où le code supprime des lignes ; ni `TRUNCATE` ni DDL ;
- **aucun droit sur `bureau` ni `tresorerie`** : les 4 vues que l'EM lit (`v_situation_membre`, `v_mois_dus`, `v_historique_cotisations`, `v_public_bureau`) lui sont ouvertes par une migration de l'EB ;
- un bloc **transitoire** donne en plus à l'admin v1, encore dans l'EM, l'écriture sur des tables que l'EB écrit en v2. **EM-026 le retire.**

Les **migrations restent lancées avec `postgres`** : `alembic/env.py` refuse `upgrade`, `downgrade` et `stamp` connectés en `em_api`.

L'API refuse de démarrer si `DATABASE_URL` est définie avec `ENVIRONMENT=development` et qu'elle se connecte avec un autre rôle qu'`em_api` (ou `em_api.<ref>`), par exemple `postgres` ou `eb_api`, ou qu'elle vise le projet de production. En `production`, `postgres` reste accepté tant que la v1 tourne. La base locale (`LOCAL_DB_*`, sans `DATABASE_URL`) n'est pas concernée. Code : [`app/core/connection_guard.py`](api/app/core/connection_guard.py).

**Mettre en place `em_api` sur la base de dev (une fois, par Wilfried, après la fusion d'EM-065) :**

1. Appliquer la migration comme toute autre (« Appliquer en dev » ci-dessus), **avec `postgres`**. `alembic current` affiche `27ec4af28567 (head)`.
2. Générer un mot de passe sur votre poste :

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

3. Dans l'éditeur SQL du projet `manssuetude-dev`, dans un nouvel onglet :

   ```sql
   alter role em_api with password '<mot de passe généré>';
   ```

   Puis **supprimer cet onglet** : Supabase garde le texte des requêtes.

4. Ranger dans **Bitwarden**, entrée « EM dev · em_api (manssuetude-dev) », le mot de passe et la `DATABASE_URL` complète (Supabase > Connect > **Transaction pooler**) :

   ```
   postgresql://em_api.jntenxczjjdrvcbwpylh:<mot de passe>@<hôte du transaction pooler>:6543/postgres
   ```

   Le mot de passe ne contient que des lettres, des chiffres, `-` et `_` : rien à encoder dans l'URL.

5. Facultatif : coller [`api/tests/sql/role_em_api_test.sql`](api/tests/sql/role_em_api_test.sql) dans l'éditeur SQL de la dev. Il ne laisse aucune donnée et chaque contrôle affiche `OK`. Sur la dev, les faux schémas qu'il crée n'en sont pas : `bureau` et `tresorerie` existent déjà, il n'y ajoute qu'une table de test, annulée à la fin.

Cette URL sert au nouveau projet Vercel en Services (EM-066). L'ancien `.env` d'un développeur garde les variables `DB_*` avec `postgres` pour lancer les migrations.

### Production

Les migrations de production sont appliquées **uniquement par Wilfried, le jour de la mise en production**, à la fusion de `develop` dans `main`. **Aucun développeur n'applique de migration en prod.**

1. Sauvegarde de la base de production (`pg_dump`, conservée hors de Supabase).
2. Répétition complète sur une copie jetable restaurée depuis cette sauvegarde : migration EM, puis migration EB, puis scripts de reprise des données ([`docs/schema-workspace/` §7](docs/schema-workspace/README.md)), puis contrôles.
3. Même séquence sur la production, puis `alembic current` et `alembic check`.

### Garde-fou contre la production

[`alembic/env.py`](api/alembic/env.py) refuse, avant même de se connecter, toute commande qui écrit dans la base (`upgrade`, `downgrade`, `stamp`, ou un appel d'Alembic depuis Python) quand l'hôte ou l'utilisateur de connexion contient la référence du projet de production (`rbfjefhqlmujqxcogufu`). Les commandes en lecture seule (`current`, `check`, `history`, `heads`, `revision`) restent possibles.

Le refus ne se lève qu'avec la variable `ALLOW_PROD_MIGRATION=oui`, **réservée à Wilfried le jour de la mise en production** :

```bash
ALLOW_PROD_MIGRATION=oui alembic upgrade head
```

Ce garde-fou rattrape une erreur, il ne remplace pas la règle : le `.env` d'un développeur ne contient jamais les identifiants de production. Code : [`app/core/migration_guard.py`](api/app/core/migration_guard.py), tests : [`tests/test_migration_guard.py`](api/tests/test_migration_guard.py).

---

## Git, CI et déploiement

**Avant de contribuer, lire [`CONTRIBUTING.md`](CONTRIBUTING.md)** : nommage des branches, format des commits, pull requests, CI, format des routes et des erreurs d'API.

Modèle de branches : `main` (protégée, production) / `develop` (intégration de la v2, cible de toutes les PR). Les anciennes branches `front` et `back` (v1) ne servent plus. Protection de `main`, checks CI, hooks Husky et déploiement : [`docs/WORKFLOWS.md`](docs/WORKFLOWS.md).

- `main` exige une **pull request** pour merger (pas de push direct, y compris admins) et les checks CI `frontend` + `backend` au vert
- Chaque push (branche ou PR) déclenche la CI : lint + format + build côté frontend ; compilation, migrations sur base vide et `pytest` côté backend ; recherche de secrets (gitleaks) et contrôle des messages de commit (pas de `Co-Authored-By`)
- **Règle : seuls les auteurs humains apparaissent dans l'historique.** Jamais de ligne `Co-Authored-By` ni de signature d'outil ou d'IA dans un message de commit, même quand un assistant a aidé ([`CONTRIBUTING.md`](CONTRIBUTING.md), section « Commits »). La CI (job `commit-messages`) refuse déjà une PR ou un push qui en contient. Le 29/12/2026, l'historique a été réécrit pour retirer les deux lignes `Co-authored-by: Claude` qui y restaient : un clone fait avant cette date se supprime et se reclone, ou se remet à niveau par `git fetch` puis `git reset --hard origin/develop`, sans repousser ses anciennes branches
- Un merge dans `main` déclenche le déploiement automatique des deux projets Vercel v1 ; un push sur `develop` déploie la dev sur le projet `espace-membre` (voir [Environnements](#environnements))

---

## Documentation complète

| Document                                                                       | Description                              |
| ---------------------------------------------------------------------------------- | -------------------------------------------- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)                                       | Architecture v2 : rôle de l'EM, environnements, propriété des données, qui écrit quoi, rôles, organisation du code |
| [CONTRIBUTING.md](CONTRIBUTING.md)                                                 | Conventions : branches, commits, PR, CI, routes et erreurs d'API, nommage |
| [docs/WORKFLOWS.md](docs/WORKFLOWS.md)                                             | Protection de `main`, checks CI, hooks Husky, déploiement |
| [docs/schema-workspace/](docs/schema-workspace/README.md)                          | Schéma de données commun EM / EB           |
| [api/docs/](api/docs/)                             | Guides API v1 détaillés par domaine (les parties admin partent dans l'EB) (auth, sessions, thèmes, ressources, sondages, questionnaires, commissions, bibliothèque, locations, invitations, templates d'activité, restrictions invités) |
| [web/PROJECT_OVERVIEW.md](web/PROJECT_OVERVIEW.md) | Vue d'ensemble frontend (v1)               |

Environnement de dev : https://dev.membre.manssuetude.com
