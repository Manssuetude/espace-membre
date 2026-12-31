# Contribuer

> Conventions de travail de **Manssuétude Workspace** : Espace Membre (EM) et Espace Bureau (EB).
>
> Les sections 1 à 6 sont **communes** : elles sont identiques dans les deux dépôts. Une modification se fait dans les deux dépôts, dans la même journée. La section 7 est **propre à chaque application**.

---

## 1. Branches

| Branche              | Rôle                                                                                     |
| -------------------- | ---------------------------------------------------------------------------------------- |
| `main`               | Version stable, protégée, déployée en **production**. Personne n'y pousse directement.   |
| `develop`            | Branche d'intégration, déployée en **dev**. Cible des PR de série.           |
| `serie/<nom-court>` | Une série de tâches, créée depuis `develop`. Cible des PR de tâche de la série. |
| `feature/<ID>-court` | Une fonctionnalité, une tâche de documentation ou de maintenance, créée depuis la branche de sa série. |
| `fix/<ID>-court`     | Une correction, créée depuis la branche de sa série.                                                  |

- `<ID>` est l'identifiant de la tâche dans le backlog, **en majuscules, tel qu'il y figure** : `EM-016`, `EB-025`, `COM-008`.
- `court` est un résumé de deux à quatre mots, en minuscules, séparés par des tirets.
- Une branche par tâche. Elle est supprimée après fusion.

```bash
git switch serie/annuaire && git pull
git switch -c feature/EM-016-annuaire-membres
```

Les branches créées avant cette règle (`feat/em-006-…`, `chore/em-003-…`, `front`, `back`) gardent leur nom.

## 2. Commits

Format : **`type(ID): message`**

| Type       | Usage                                            |
| ---------- | ------------------------------------------------ |
| `feat`     | Nouvelle fonctionnalité                          |
| `fix`      | Correction de bug                                |
| `docs`     | Documentation seule                              |
| `chore`    | Maintenance, configuration, CI, dépendances      |
| `refactor` | Changement de code sans changement de comportement |
| `test`     | Ajout ou modification de tests                   |

```
feat(EM-016): list members in the directory with their commissions
fix(EB-025): refuse a payment on a closed financial year
docs(COM-008): add CONTRIBUTING.md
```

- Le message dit ce que fait le commit, à l'impératif, en une ligne courte. Il est écrit dans la langue habituelle du dépôt. Un corps de message est bienvenu pour expliquer le pourquoi.
- Si un commit couvre plusieurs tâches, les identifiants sont séparés par une virgule : `chore(EM-006,COM-002): …`.
- **Seuls les auteurs humains apparaissent.** Jamais de ligne `Co-Authored-By`, jamais de signature d'outil ou d'IA (« Generated with… »), même quand un assistant a aidé à écrire le code. La CI refuse une pull request qui en contient (section 5).
- Si un commit fautif n'est pas encore poussé : `git commit --amend` pour le dernier, sinon réécrire les messages avant de pousser. S'il est déjà poussé sur la branche de la PR, réécrire la branche et la repousser avec `git push --force-with-lease` (jamais sur `develop` ni `main`).

## 3. Pull requests

- **Une PR de tâche vise la branche de sa série** (`serie/<nom-court>`), une PR par tâche. À la fin de la série, une seule PR de `serie/<nom-court>` vers `develop`, avec `[deploy]` dans son titre, ce qui déploie la dev une seule fois : le compte Vercel est limité à 100 déploiements par jour.
- **Une migration à appliquer bloque sa PR** jusqu'à l'accord de Wilfried.
- **Déployer la dev à la main**, sans accès à Vercel : onglet **Actions** du dépôt > workflow de déploiement de la dev (`deploy-dev.yml` : « Deploy dev » dans l'EM, « Déployer la dev » dans l'EB) > **Run workflow**, branche `develop`. Même chose en ligne de commande : `gh workflow run deploy-dev.yml --ref develop`, suivi avec `gh run watch`. Le Deploy Hook construit toujours le dernier commit de `develop`. Un run vert dit seulement que le déploiement est demandé : vérifier ensuite la dev en ligne. À réserver à la fin d'une série, ou à la demande de Wilfried.
- Seule la livraison `develop` → `main` vise `main`. Elle est faite par Wilfried le jour de la mise en production.
- Le modèle [`.github/pull_request_template.md`](.github/pull_request_template.md) est rempli : tâche du backlog, ce qui change, comment c'est testé, migration oui ou non, captures si un écran change.
- Une PR reste petite : une tâche du backlog, rarement plus.
- La CI est verte et la PR est relue avant fusion. Les conversations de relecture sont résolues.
- Le titre suit le format des commits : `feat(EM-016): annuaire des membres`.

### Tenir le backlog à jour

Le [backlog](https://docs.google.com/spreadsheets/d/1Tetfd3cV0ZIY6Fl_vH0OW929VuKNFaqWArpgcHeF3aI/edit) est le seul outil de suivi. Il est tenu à jour **au fil du travail**, pas en fin de semaine (une IA bien connectée au Sheet peut le faire à ta place) :

- au début d'une tâche : statut « En cours », ton prénom dans « Développeur » (pour une tâche « À attribuer », prévenir Wilfried avant) ;
- bloqué par une autre tâche ou une décision : statut « Bloqué », explication dans « Remarque » ;
- PR fusionnée : statut « Terminé », avec dans « Remarque » la date, le numéro de la PR et ce qui reste éventuellement à faire ;
- une décision prise en cours de route s'écrit dans « Remarque », datée. Un besoin nouveau devient une tâche demandée à Wilfried, jamais un identifiant inventé.

### Travailler avec une IA

Coder avec une IA est permis et encouragé. Les règles :

- **L'auteur humain répond de tout le code** : il le relit, le comprend et le teste avant d'ouvrir la PR. Seul l'auteur humain apparaît dans les commits (section 2), et la CI le vérifie.
- **Point d'entrée de l'IA** : `CLAUDE.md` et `AGENTS.md` à la racine du dépôt. Elle les lit avant de coder, avec ce fichier et `docs/schema-workspace/`.
- **Plan avant le code** pour une tâche du backlog : fichiers touchés, migration oui ou non, tests. Une question de fonctionnement se pose à Wilfried, l'IA ne la tranche pas seule.
- **Jamais de secret ni de donnée réelle** dans une conversation avec une IA : ni `.env`, ni `.env.prod`, ni clé, ni mot de passe, ni donnée de membre.
- **L'IA n'applique aucune migration**, même en dev, ne touche jamais à la production et ne contourne aucune règle de ce fichier, même si on le lui demande.

## 4. Migrations de la base

La base est partagée. Le schéma `public` appartient à l'EM (Alembic), les schémas `bureau` et `tresorerie` à l'EB (SQL).

- Procédure complète, pas à pas : [EM, README, section « Migrations »](https://github.com/Manssuetude/espace-membre/blob/develop/README.md#migrations) pour `public` ; [EB, `supabase/README.md`](https://github.com/Manssuetude/Espace-Bureau/blob/develop/supabase/README.md) pour `bureau` et `tresorerie`.
- Toute modification de schéma passe par une migration dans une PR. **Jamais de modification à la main dans Supabase.**
- Une table partagée ne change pas sans l'accord des deux équipes. La référence [`docs/schema-workspace/`](https://github.com/Manssuetude/espace-membre/tree/develop/docs/schema-workspace) est mise à jour dans la même PR.
- Une migration déjà appliquée n'est jamais modifiée : on en écrit une nouvelle.
- En **dev**, **Wilfried applique la migration**. La PR qui la porte donne la commande à lancer et n'est fusionnée qu'après son application en dev (section 3). Si l'évolution touche les deux dépôts : **EM d'abord, puis EB**.
- En **production**, uniquement Wilfried, le jour de la mise en production, après sauvegarde et répétition sur une copie jetable. **Aucun développeur n'applique de migration en prod.**

## 5. Intégration continue

Chaque pull request et chaque push sur `develop` ou `main` lance la CI. Une PR ne se fusionne que si tous les jobs sont verts.

| Job               | Ce qu'il vérifie                                                                                       |
| ----------------- | ------------------------------------------------------------------------------------------------------ |
| Jobs applicatifs  | Lint, formatage, build et tests de chaque application (détail dans la section 7 et dans le workflow)    |
| `gitleaks`        | Aucun secret (clé d'API, mot de passe, jeton) dans tout l'historique Git                               |
| `commit-messages` | Aucun commit de la PR (ou du push) ne contient `Co-Authored-By` ni signature d'outil d'IA               |

**Si `gitleaks` échoue :**

- **Vrai secret** : il est considéré comme divulgué, car le dépôt est public. Prévenir Wilfried, **révoquer et remplacer la clé d'abord**, puis la retirer du code. La supprimer dans un nouveau commit ne suffit pas : elle reste dans l'historique.
- **Faux positif** (exemple de documentation, valeur de test) : remplacer la valeur par un marqueur (`<JWT>`, `<API_KEY>`). Si ce n'est pas possible, ajouter l'empreinte (`Fingerprint`) de la détection dans `.gitleaksignore`, avec une ligne de commentaire qui dit pourquoi. L'empreinte ne contient pas la valeur.

Pour lancer le même contrôle en local : `gitleaks git . --log-opts="--all"` (installation : `brew install gitleaks`).

## 6. Secrets et environnements

- **Aucun secret dans le dépôt**, qui est public : ni dans le code, ni dans un commit, une issue, une PR ou une capture d'écran.
- Les `.env` ne sont jamais commités. Seuls les modèles `.env*.example` le sont, avec des valeurs fictives ou `<transmis à part>`.
- **Le `.env` local d'un développeur pointe toujours sur la dev, jamais sur la production.** Les identifiants de production ne se trouvent que dans les variables d'environnement Vercel et dans Bitwarden.
- Aucune donnée réelle de membre dans les tests ni dans le jeu de données de dev.

---

## 7. API et nommage — Espace Membre

> Propre à l'EM. Dans l'EB, cette section renvoie à `docs/conventions.md`.
>
> Elle décrit le code tel qu'il est aujourd'hui. Les nouvelles routes et les nouvelles tables suivent ce format, même quand un format jugé meilleur existe ailleurs : la cohérence prime.

### 7.1 Routes

```
route (app/api/v1/<domaine>.py) → dépendances (droits) → schéma Pydantic → service → APIResponse
```

- **Préfixe** `/api/v1/<domaine>`, domaine au pluriel en kebab-case : `/api/v1/sessions`, `/api/v1/activity-templates`, `/api/v1/award-wins`.
- **Un routeur par domaine** dans `app/api/v1/<domaine>.py`, monté dans `app/main.py`. Un domaine réservé aux membres (pas aux invités) est monté avec `dependencies=members_only`.
- **Chemins**, relatifs au préfixe :

  | Méthode et chemin                            | Usage                                                |
  | -------------------------------------------- | ---------------------------------------------------- |
  | `GET ""`                                     | Lister (avec `page` et `limit` si la liste est paginée) |
  | `POST ""`                                    | Créer                                                |
  | `GET /{<ressource>_id}`                      | Lire un élément : `/{session_id}`, `/{theme_id}`     |
  | `PATCH /{<ressource>_id}`                    | Modifier (`PUT` n'est utilisé que deux fois)         |
  | `DELETE /{<ressource>_id}`                   | Supprimer                                            |
  | `GET /me`, `/me/<…>`                         | Données du membre connecté : `/me/history`           |
  | `/{parent_id}/<sous-ressource>/{enfant_id}`  | Sous-ressource : `/{commission_id}/members/{user_id}` |
  | `POST` / `DELETE /{<ressource>_id}/<action>` | Action et son inverse : `/{session_id}/register`     |
  | `/admin/<…>`                                 | Variante réservée aux administrateurs                |

- Segments de chemin en kebab-case (`/am-i-curator`, `/nomination-stats`), paramètres en `snake_case` (`{commission_id}`).
- **Droits** : toujours par les dépendances de `app/dependencies.py` (`get_current_user`, `get_current_admin`, `get_current_super_admin`, `get_optional_user`), jamais en décodant le jeton dans la route.
- **Réponse** : toutes les routes déclarent `response_model=APIResponse` et renvoient l'enveloppe de `app/schemas/common.py`, avec le statut HTTP 200 :

  ```json
  { "success": true, "message": "Texte optionnel", "data": { "...": "..." }, "errors": null }
  ```

- **Listes paginées** : paramètres de requête `page` (à partir de 1) et `limit` (1 à 100). `data` contient alors un `PaginatedResponse` : `{ "data": [...], "total": 42, "page": 1, "limit": 10, "totalPages": 5 }`.
- **Champs JSON en camelCase** (`firstName`, `maxParticipants`). Les schémas Pydantic déclarent l'attribut en camelCase avec un alias snake_case qui lit la colonne SQLAlchemy : `firstName: str = Field(..., alias="first_name")`, et `populate_by_name = True`.
- Chaque domaine est décrit dans son guide, `api/docs/<DOMAINE>_API_GUIDE.md`, mis à jour dans la même PR que ses routes.

### 7.2 Erreurs

Les erreurs sortent au format FastAPI, que le front lit dans `web/src/services/api/client.ts` :

| Statut | Corps                                                         | Levée par                                   | Affichage côté front                       |
| ------ | ------------------------------------------------------------- | ------------------------------------------- | ------------------------------------------ |
| 400    | `{ "detail": "message" }`                                     | `BadRequestException`                       | Toast avec le message                      |
| 401    | `{ "detail": "message" }`                                     | `UnauthorizedException`, dépendances d'auth | Déconnexion et retour à `/auth/login`      |
| 403    | `{ "detail": "message" }`                                     | `ForbiddenException`                        | Rien (silencieux)                          |
| 404    | `{ "detail": "message" }`                                     | `NotFoundException`                         | Toast « Ressource non trouvée. »           |
| 409    | `{ "detail": "message" }`                                     | `ConflictException`                         | Toast avec le message                      |
| 422    | `{ "detail": [{ "loc": [...], "msg": "...", "type": "..." }] }` | Validation Pydantic, automatique            | Toast avec les messages de validation      |
| 500    | `{ "success": false, "message": "Internal server error", "request_id": "..." }` | Middleware de `app/main.py`  | Toast « Erreur serveur… »                  |

- Une nouvelle route lève **les exceptions de `app/core/exceptions.py`**, pas `HTTPException` directement. Le code plus ancien en contient encore : on le convertit quand on y touche.
- Le `detail` peut être affiché tel quel à un membre : il est écrit en français, sans détail interne (SQL, trace Python, identifiant technique).
- Le front gère déjà les erreurs globalement : un composant n'ajoute pas son propre toast d'erreur générique.

### 7.3 Nommage

**Base de données (schéma `public`)**

| Élément         | Convention                                                | Exemple                                     |
| --------------- | --------------------------------------------------------- | ------------------------------------------- |
| Table           | `snake_case`, anglais, **pluriel**                        | `users`, `book_loans`                       |
| Table de liaison | `<entité>_<entités>`                                     | `commission_members`, `session_attendances` |
| Clé primaire    | `id`, UUID (`gen_random_uuid()`)                          | `id`                                        |
| Clé étrangère   | `<entité au singulier>_id`                                | `user_id`, `commission_id`                  |
| Date d'instant  | suffixe `_at`                                             | `created_at`, `updated_at`, `reviewed_at`   |
| Booléen         | `is_<adjectif>` ou participe                              | `is_active`, `is_online`, `attended`        |
| Index           | `idx_<table>_<colonnes>` (colonnes abrégées si besoin)    | `idx_book_loans_borrower_status`             |

Toute nouvelle table a `created_at`, et `updated_at` si ses lignes sont modifiées (trigger `public.set_updated_at()`). La référence des tables et colonnes est [`docs/schema-workspace/`](docs/schema-workspace/README.md).

**Backend (`api/app/`)**

| Élément  | Convention                                         | Exemple                                  |
| -------- | -------------------------------------------------- | ---------------------------------------- |
| Routeur  | `api/v1/<domaine au pluriel>.py`                   | `api/v1/commissions.py`                  |
| Schémas  | `schemas/<domaine au singulier>.py`                | `schemas/commission.py`                  |
| Service  | `services/<domaine au singulier>_service.py`       | `services/commission_service.py`         |
| Modèle   | `models/<entité au singulier>.py`, un par entité    | `models/commission.py`                   |
| Classes  | `PascalCase`, suffixe selon l'usage                | `CreateThemeRequest`, `ThemeResponse`    |
| Fonctions | `snake_case`, verbe explicite                     | `get_themes`, `create_theme`             |
| Tests    | `tests/test_<sujet>.py`                            | `tests/test_awards.py`                   |

**Frontend (`web/src/`)**

| Élément        | Convention                                 | Exemple                               |
| -------------- | ------------------------------------------ | ------------------------------------- |
| Page           | `pages/{auth,member,admin}/PascalCase.tsx` | `pages/admin/CommissionDetail.tsx`    |
| Composant      | `components/PascalCase.tsx`                | `components/ResourceCard.tsx`         |
| Module d'API   | `services/api/<domaine en camelCase>.ts`   | `services/api/activityTemplates.ts`   |
| Hook           | `services/hooks/use<Domaine>.ts`           | `services/hooks/useCommissions.ts`    |
| Clés de cache  | centralisées dans `services/api/queryKeys.ts` | `queryKeys.session(id)`            |

Un nouvel endpoint côté front, c'est un module dans `services/api/`, un hook TanStack Query et une clé dans `queryKeys.ts`. Jamais d'appel axios direct dans un composant.

### 7.4 Taille et forme du code

Objectifs pour le code nouveau ou retouché (EM-085) ; un fichier existant qui les dépasse se découpe quand on le modifie, pas d'un coup.

- **Un fichier de moins de 400 lignes.** Au-delà, découper par sous-domaine (par exemple `library/` : livres, emprunts, liste d'attente).
- **Une fonction de moins de 60 lignes.** Au-delà, extraire les étapes en fonctions nommées.
- **Pas de conversion camelCase écrite à la main** (`_to_dict`, dictionnaire construit clé par clé) : une réponse de l'API est un schéma Pydantic, avec des alias camelCase (`Field(alias="…")` ou `alias_generator`) et `from_attributes=True`, que FastAPI sérialise. Le front reçoit alors toujours les mêmes clés.
- **Pas de code mort** : une fonction, un fichier ou un export que plus rien n'utilise se supprime dans la PR qui le rend inutile.
