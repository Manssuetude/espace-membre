# Architecture de l'Espace Membre (v2)

Ce document explique la place de l'Espace Membre (EM) dans Manssuétude
Workspace, à qui appartiennent les données, quelle application écrit quoi, et
où ajouter du code. Il décrit ce qui existe sur `develop` et, quand la v2
change les choses, il le dit : **Aujourd'hui** désigne le code actuel (la v1,
encore en production), **Cible v2** ce que la v2 doit livrer.

Les références sont, dans cet ordre :

1. le [backlog](https://docs.google.com/spreadsheets/d/1Tetfd3cV0ZIY6Fl_vH0OW929VuKNFaqWArpgcHeF3aI/edit), seul outil de suivi des tâches ;
2. le schéma de données commun, dans [`docs/schema-workspace/`](schema-workspace/README.md) ;
3. le CDC EM v2 (17/12/2026), pour le vocabulaire et les écrans. Il n'est pas
   encore réaligné (COM-026) : en cas de désaccord, le backlog et le schéma
   l'emportent.

Les conventions de code, de commits et de PR sont dans
[`CONTRIBUTING.md`](../CONTRIBUTING.md), les règles de migration dans la section
[« Migrations » du README](../README.md#migrations).

---

## 1. Rôle de l'EM dans Manssuétude Workspace

Manssuétude Workspace réunit les outils de l'association : le site public,
l'Espace Membre, l'Espace Bureau, le Google Workspace et les services externes.

- **L'Espace Membre est l'application des membres et des invités.** Il affiche
  ce que le Bureau a préparé et enregistre ce que fait le membre : s'inscrire,
  scanner sa présence, compléter son profil, voter, répondre, proposer,
  emprunter un livre, envoyer un retour.
- **L'Espace Bureau (EB)**, dans le dépôt
  [`Espace-Bureau`](https://github.com/Manssuetude/Espace-Bureau), reprend
  **toute l'administration** : membres, séances, invités, sondages,
  questionnaires, Awards, annonces, commissions, trésorerie.
- Les deux applications partagent une seule base Supabase et sont mises en
  production le même jour.

**Aujourd'hui**, l'EM contient encore un espace d'administration (v1) :

| Côté | Ce qui existe |
|---|---|
| Frontend | 22 pages dans `src/pages/admin/` (séances, sondages, thèmes, ressources, membres, retours, formats, questionnaires, commissions, Awards et cérémonie, tableau de bord), sous `/admin` |
| Backend | 75 routes protégées par `get_current_admin` ou `get_current_super_admin`, réparties dans 13 des 16 routeurs, plus les contrôles de rôle faits dans certains services (Awards) |

**Cible v2** : aucun écran ni aucune route d'administration dans l'EM. Ce
qui existe reste en place, parce que la v1 tourne en production, mais **on n'y
ajoute plus rien**. Il est retiré domaine par domaine, au fur et à mesure que
l'EB reprend la fonction (tâche **EM-026**, testée avec le compte admin de
test).

---

## 2. Vue d'ensemble

```mermaid
flowchart LR
    membre(["Membre ou invité"])
    bureau_user(["Membre du Bureau"])

    subgraph vercel["Vercel"]
        em_front["Frontend EM<br/>React + Vite"]
        em_api["API EM<br/>FastAPI"]
        eb_front["Frontend EB<br/>React (web/)"]
        eb_api["API EB<br/>FastAPI (api/)"]
    end

    subgraph supabase["Base Supabase partagée (PostgreSQL)"]
        public[("schéma public<br/>EM, Alembic")]
        bureau_s[("schéma bureau<br/>EB, SQL")]
        treso[("schéma tresorerie<br/>EB, SQL")]
    end

    resend["Resend<br/>(mails)"]
    r2["Cloudflare R2<br/>(fichiers)"]

    membre --> em_front
    bureau_user --> eb_front
    em_front -- "axios + JWT" --> em_api
    eb_front --> eb_api
    em_api -- "lecture et écriture" --> public
    em_api -. "lecture de vues seulement" .-> bureau_s
    em_api -. "lecture de vues seulement" .-> treso
    eb_api --> public
    eb_api --> bureau_s
    eb_api --> treso
    em_api --> resend
    em_api --> r2
    eb_api --> resend
```

L'API EM ne lit `bureau` et `tresorerie` qu'à travers quatre vues, filtrées sur
le membre connecté : `bureau.v_public_bureau` (page Bureau),
`tresorerie.v_situation_membre`, `tresorerie.v_mois_dus` et
`tresorerie.v_historique_cotisations` (cotisations, phase 2). Elle n'écrit rien
dans ces deux schémas.

### Environnements

Il n'y a **pas de préproduction** : on développe et on teste sur la dev, et la
mise en production est répétée sur une copie jetable de la prod (décision EB
0009, EM-004).

| | Dev | Prod |
|---|---|---|
| Branche Git | `develop` | `main` |
| Frontend EM | `dev.membre.manssuetude.com` | `membres.manssuetude.com` (l'ancien `membre.manssuetude.com` y redirige) |
| API EM | `dev.membre.manssuetude.com/api` (même projet que le front, EM-066) | `apis.manssuetude.com` |
| Frontend EB | `dev.bureau.manssuetude.com` | `bureau.manssuetude.com` |
| API EB | `dev.bureau.manssuetude.com/api` | `bureau.manssuetude.com/api` (prévu, même projet que le front EB) |
| Base Supabase | projet `manssuetude-dev` | projet `espace-membre` |
| Mails (Resend) | domaine `dev.manssuetude.com` | domaine de production |
| Fichiers (R2) | bucket de dev | bucket de production |
| Comptes | comptes de test, noms des personnes du projet seulement | membres réels |

- Chaque fusion dans `develop` déploie la dev, et chaque fusion dans `main`
  déploie la prod. En dev, le frontend et l'API EM sont un seul projet Vercel
  en mode Services, `espace-membre` (EM-066, [décision 0001](decisions/0001-un-projet-vercel-services.md)) ;
  la prod v1 garde ses deux projets jusqu'à la mise en production.
- La v2 est livrée en une fois : Wilfried fusionne `develop` dans `main` le
  jour de la mise en production.
- En local, l'API tourne sur `http://localhost:8000` et le front sur
  `http://localhost:5173`. Le `.env` local pointe toujours sur la dev, jamais
  sur la prod (voir le README).

---

## 3. Propriété des données

| Schéma | Propriétaire | Comment il évolue |
|---|---|---|
| `public` | EM | Migrations **Alembic**, dans ce dépôt (`api/alembic/versions/`) |
| `bureau` | EB | Migrations **SQL**, dans le dépôt EB |
| `tresorerie` | EB | Migrations **SQL**, dans le dépôt EB |

- **Une table partagée ne change pas sans l'accord des deux équipes.** Le
  schéma commun (`docs/schema-workspace/`) est mis à jour dans la même PR que la
  migration.
- Toutes les tables de la v2 ont été créées d'un coup, une migration par dépôt :
  celle de l'EM d'abord (EM-006), puis celle de l'EB, qui a des clés étrangères
  vers `public`. Ensuite, on ne touche plus au schéma sauf nouvelle décision
  commune.
- Jamais de modification à la main dans Supabase, même en dev.
- Alembic ignore tous les schémas autres que `public` (filtre `include_name`
  dans `alembic/env.py`, COM-002). Sans ce filtre, un `autogenerate`
  proposerait de supprimer les tables de l'EB et celles de Supabase.

**Aujourd'hui**, les tables de la v2 existent déjà dans `public` et leurs
modèles SQLAlchemy sont écrits (`member_consents`, `session_attendances`,
`events`, `announcements`, `notifications`, `calendar_feeds`, `projects`,
`taskforces`…), mais aucune route ne les utilise encore.

---

## 4. Qui écrit quoi

**Règle : une action n'est codée que dans une seule application.** L'EM écrit
les actions du membre, l'EB celles du Bureau. Les deux applications peuvent lire
la même table.

Le détail, table par table, est dans
[`schema-workspace/qui_ecrit_quoi.csv`](schema-workspace/qui_ecrit_quoi.csv). En
résumé, pour le schéma `public` :

| Domaine | L'EM écrit (action du membre) | L'EB écrit (action du Bureau) |
|---|---|---|
| **Membres** | Son profil (`users`, partie profil), ses consentements (`member_consents`), ses codes de connexion (`otps`) | Rôle, statut et fiche (`users`) ; les rôles du Bureau (`bureau.role_assignments`) |
| **Commissions** | Sa candidature (`commission_applications`) ; la vie d'une taskforce (`taskforce_members`, `taskforce_tasks`) | Commissions, membres et droits (`commissions`, `commission_members`, `commission_permissions`), décision sur les candidatures, groupes de travail, projets, création des taskforces |
| **Séances et présences** | Son inscription (`session_registrations`), sa présence par scan du QR code (`session_attendances`, méthode `qr`), son inscription à un événement (`event_registrations`) | Séances, objectifs, formats, lieux, événements ; ouverture du QR code (`attendance_windows`) ; présences saisies à la main ou sur place |
| **Programme et avis** | Proposition de thème (`themes`), votes (`poll_votes`), réponses aux questionnaires (`questionnaire_responses`, `questionnaire_answers`) | Décision sur les thèmes, fenêtres de proposition, sondages, questionnaires |
| **Ressources** | Ressources et comptes rendus (`resources`), par les commissions qui en ont la capacité ; lecture anonyme (`resource_reads`) | Rien : plus de circuit de validation en v2 |
| **Retours** | Envoi d'un retour (`feedbacks`) | Traitement et réponse (`feedbacks`) |
| **Invités** | La demande d'invitation d'un membre (`invitation_requests`) | Invitations (`session_invites`), décisions (`guest_decisions`), exceptions à la limite de 3 invitations |
| **Awards** | Nominations et votes (`award_nominations`, `award_votes`) | Catégories, candidats, paramètres et phases, lauréats, badges |
| **Bibliothèque** | Tout (`books`, `book_requests`, `book_loans`, `book_wishlist_items`, `book_notifications`) : la bibliothèque appartient aux membres | Rien |
| **Annonces** | Lecture anonyme (`announcement_reads`) | Annonces et cibles (`announcements`, `announcement_targets`), documents de gouvernance |
| **Notifications** | Ses préférences (`notification_preferences`), son agenda (`calendar_feeds`), ses abonnements push | Rien de propre |

Trois tables techniques sont écrites par les deux applications, à travers un
service commun : `notifications` (COM-013), `email_daily_counters` (COM-014,
seul compteur partagé, pour le quota Resend) et `push_subscriptions`.

Avant de coder une écriture, cherchez la table dans `qui_ecrit_quoi.csv`. Si
elle est marquée **EB**, l'écran et la route vont dans l'Espace Bureau, pas ici.

---

## 5. Connexion et rôles

### Connexion par code mail

```mermaid
sequenceDiagram
    actor M as Membre ou invité
    participant F as Frontend EM
    participant A as API EM
    participant R as Resend
    M->>F: Saisit son adresse mail
    F->>A: POST /api/v1/auth/send-otp
    A->>R: Envoie un code à 6 chiffres (valable 10 min)
    R-->>M: Mail avec le code
    M->>F: Saisit le code
    F->>A: POST /api/v1/auth/verify-otp
    A-->>F: Jeton JWT (7 jours au plus), lié à une session (member_sessions)
    F->>A: Appels suivants avec le jeton (en-tête Authorization)
```

- Pas de mot de passe. Le jeton est gardé dans `localStorage` et injecté par
  `src/services/api/client.ts`.
- Côté API, l'utilisateur courant vient toujours des dépendances de
  `app/dependencies.py` (`get_current_user`, `get_optional_user`,
  `block_guests`), jamais d'un décodage du jeton à la main.
- Seul un compte au statut `active` se connecte.
- Depuis EM-007, seule une empreinte du code est stockée (HMAC-SHA256), 5 codes
  faux bloquent l'adresse 15 minutes, et une adresse reçoit au plus 5 codes par
  heure. La demande de code donne la même réponse pour toutes les adresses.
- **Depuis EM-008, une vraie déconnexion.** Chaque connexion ouvre une session
  (`public.member_sessions`, une par appareil), dont l'id est dans le JWT
  (claim `sid`). Le jeton est refusé dès que sa session est terminée :
  déconnexion de cet appareil, suspension du membre (toutes ses sessions),
  7 jours écoulés ou 24 h sans activité. Un jeton sans `sid` est refusé.
- **L'EB se connecte aussi par code mail pendant le développement**, avec sa
  propre API.

### Rôles

| | Aujourd'hui (v1) | Cible v2 |
|---|---|---|
| `users.role` | `CHECK role IN ('guest','member','admin','super_admin')`, hiérarchie `super_admin` > `admin` > membre | `guest` ou `member` seulement : la contrainte est resserrée à la mise en production |
| `users.status` | `active` ou `suspended` (`CHECK`) | Inchangé ; un membre sorti est `suspended` |
| Droits d'administration | Rôles `admin` et `super_admin`, dans l'EM | Rôles du Bureau dans l'EB (`bureau.role_assignments`) et capacités par commission (`commission_permissions`) |

À la mise en production, les `admin` et `super_admin` deviennent `member` et
reçoivent leur rôle dans `bureau.role_assignments` (script de reprise, voir le
§ 7 du schéma commun).

### Ce que voit chacun (cible v2)

| Profil | Ce qu'il voit et fait dans l'EM |
|---|---|
| **Membre** (`member`, `active`) | Tout l'Espace Membre : accueil, profil, annuaire, séances et présences, programme, ressources, bibliothèque, commissions, Awards, annonces, notifications |
| **Invité** (`guest`, `active`) | Ses séances, leurs ressources et son mini-profil. Le serveur refuse le reste. Il scanne aussi le QR code de présence. Il n'apparaît ni dans l'annuaire ni dans le trombinoscope (EM-023) |
| **Membre sorti ou suspendu** (`suspended`) | Rien : la connexion est refusée |

Les membres du Bureau utilisent l'EM comme tous les membres, avec leur adresse
personnelle, et gèrent l'association dans l'EB.

**Aujourd'hui**, l'invité est bloqué sur les routeurs montés avec
`members_only` (dépendance `block_guests`) et `get_current_user` vérifie qu'il
a accès à au moins une séance (voir
[`GUEST_USER_RESTRICTIONS.md`](../api/docs/GUEST_USER_RESTRICTIONS.md)).

---

## 6. Organisation du code

### Backend (`api/`)

```
app/
├── main.py            App FastAPI, CORS, middleware de journalisation, montage des routeurs
├── dependencies.py    Utilisateur courant, blocage des invités, contrôles d'accès
├── api/v1/            Un routeur par domaine, monté sous /api/v1/<domaine>
├── schemas/           Pydantic : validation des entrées, forme des réponses
├── services/          Logique métier, un service par domaine (*_service.py)
├── models/            Modèles SQLAlchemy, un fichier par entité ou groupe d'entités
├── core/              config.py, security.py, exceptions.py, cache.py, migration_guard.py
└── database.py        Session PostgreSQL (get_db)
alembic/versions/      Migrations du schéma public
tests/                 pytest, sur une base Postgres locale dédiée
```

Les dépendances vont toujours vers le bas : route → schéma → service → modèle.
Une route valide l'entrée, vérifie les droits, appelle le service et renvoie un
schéma. Seul le service orchestre plusieurs modèles.

### Frontend (`web/src/`)

```
pages/{auth,member,admin}/   Écrans, par rôle (admin/ : v1, à ne plus enrichir)
components/                  Composants réutilisables, layouts, ProtectedRoute, BlockGuestRoute
services/api/                Un module d'appels axios par domaine ; client.ts ; queryKeys.ts
services/hooks/              Hooks TanStack Query (use*.ts)
contexts/                    AuthContext, PageTitleContext, UpcomingSessionsContext
types/, utils/               Types par domaine, fonctions utilitaires
```

Un composant n'appelle jamais axios directement : page → hook → module d'API →
`client.ts`. Les erreurs d'API sont déjà affichées par `client.ts`.

### Où ajouter quoi

| Vous ajoutez | Où |
|---|---|
| Une route d'API | `app/api/v1/<domaine>.py` (nouveau domaine : nouveau fichier, monté dans `app/main.py`), au format décrit dans `CONTRIBUTING.md` § 7 |
| La logique métier | `app/services/<domaine>_service.py` |
| La forme d'une entrée ou d'une réponse | `app/schemas/<domaine>.py` ; ne renvoyer que les champs autorisés pour l'appelant |
| Une colonne ou une table de `public` | `app/models/`, puis une révision Alembic, avec l'accord des deux équipes et la mise à jour de `docs/schema-workspace/` |
| Un contrôle d'accès | `app/dependencies.py`, ou dans le service s'il dépend des données (propriétaire d'une ressource, par exemple) |
| Un test | `tests/`, sans donnée réelle de membre |
| Un écran membre | `src/pages/member/`, avec sa route dans `src/App.tsx` |
| Un appel d'API côté front | `src/services/api/<domaine>.ts`, un hook dans `src/services/hooks/`, la clé dans `queryKeys.ts` |
| Un écran ou une route d'administration | **Nulle part ici** : dans l'Espace Bureau |

---

## 7. Points d'attention connus

| Sujet | Aujourd'hui | Tâche |
|---|---|---|
| **Réponses trop larges** | La liste des membres et les fiches (`/api/v1/users`) renvoient téléphone, adresse et code postal à tout membre connecté. | **EM-009** : seulement les champs toujours visibles et ceux que le membre a choisi de montrer (vue `directory_members`) ; jamais l'adresse, le code postal ni le contact d'urgence |
| **Envois groupés bloquants** | `poll_service.create_poll` envoie un mail à chaque membre actif, un par un, avant de répondre. La requête dure autant que l'envoi. | **EM-012** : envois groupés en tâche de fond |

Autres points :
- Journaux : depuis EM-007, une ligne par requête (identifiant, méthode, route,
  statut, durée), sans corps, en-têtes ni adresse IP ; adresses mail et jetons
  sont masqués dans tous les journaux (`app/core/log_privacy.py`).
- Un seul cron Vercel existe aujourd'hui (`/api/v1/awards/cron/tick`, une fois
  par jour). Il servira de base aux déclenchements différés (rappels,
  expiration des invitations).
- Une partie du code et des modèles de mails utilise encore l'ancien domaine
  `membre.manssuetude.com`, qui redirige vers `membres.manssuetude.com`.
