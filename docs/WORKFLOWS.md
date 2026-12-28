# Workflows Git — Espace Membre Manssuétude

> Branches, flux de travail, checks CI, hooks et déploiement du mono-repo `manssu_backend-main/` + `manssu_frontend-main/`. Les conventions (nommage des branches, commits, pull requests, API) sont dans [`CONTRIBUTING.md`](../CONTRIBUTING.md).

---

## Branches

| Branche | Usage                                                              |
| ------- | ------------------------------------------------------------------- |
| `main`  | Version stable, **protégée**, déployée en production (backend + frontend) |
| `develop` | Branche d'intégration de la **v2** (Workspace), reliée à l'environnement de dev Vercel (`api-dev.manssuetude.com`) : toutes les PR visent `develop`, livrée en une fois dans `main` après les tests sur la dev (pas de préproduction) |
| `front` | **v1, ne sert plus.** Ancienne branche de travail du frontend      |
| `back`  | **v1, ne sert plus.** Ancienne branche de travail du backend       |

La branche d'intégration est `develop` : toute pull request la vise, jamais `main`. Nommage des branches (`feature/<ID>-court`, `fix/<ID>-court`), format des commits et contenu des PR : [`CONTRIBUTING.md`](../CONTRIBUTING.md).

**Flux type :**

1. Créer une branche courte depuis `develop` (`feature/EM-016-annuaire-membres`)
2. Pousser → la CI se déclenche automatiquement
3. Ouvrir une pull request vers `develop`, en remplissant le modèle (`.github/pull_request_template.md`)
4. Tous les jobs de la CI au vert, relecture faite → fusion dans `develop` (déployée en dev)
5. Le jour de la mise en production, Wilfried fusionne `develop` dans `main` → déploiement Vercel (backend + frontend, projets séparés)

---

## Checks requis avant merge sur `main`

La branche `main` est protégée sur GitHub : les jobs CI (`frontend`, `backend`, `gitleaks`, `commit-messages`) doivent réussir, même si la PR ne touche qu'une seule des deux apps — le mono-repo est petit, ça reste peu coûteux et ça garantit qu'aucune régression croisée ne passe.

**Frontend (`manssu_frontend-main/`) :**

```bash
npm run lint          # ESLint --max-warnings 0
npm run format:check  # Prettier
npm run build          # tsc --noEmit + vite build
```

**Backend (`manssu_backend-main/`) :**

```bash
python -m compileall -q app   # vérifie la syntaxe/l'import de tout le code
alembic upgrade head          # tout l'historique des migrations passe sur une base vide (Postgres 16 du job)
pytest -q                     # suite de tests, sur la base manssu_test du job
```

**Tout le dépôt :**

- `gitleaks` : aucun secret dans l'historique Git (faux positifs acceptés dans `.gitleaksignore`) ;
- `commit-messages` : aucun commit ajouté par la PR ou le push ne contient `Co-Authored-By` ni signature d'outil d'IA.

Que faire si l'un d'eux échoue : [`CONTRIBUTING.md`](../CONTRIBUTING.md), section 5.

Détail des jobs : [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

Règles de protection appliquées sur `main` : **pull request obligatoire pour merger** (pas de push direct, même pour les admins), status checks obligatoires et à jour (`strict`), pas de force-push, pas de suppression de branche, résolution des conversations de review obligatoire.

---

## Hooks Git (Husky — frontend uniquement)

Husky n'est configuré que côté `manssu_frontend-main/` (pas d'équivalent Python côté backend : la CI y lance compilation, migrations et `pytest`).

**Hooks configurés :**

| Hook         | Déclencheur  | Action                                                                                    |
| ------------ | ------------ | ------------------------------------------------------------------------------------------ |
| `pre-commit` | `git commit` | `lint-staged` reformate avec Prettier les fichiers `.ts/.tsx/.json/.md/.css` stagés        |
| `pre-push`   | `git push`   | Vérifie que tout le frontend est formaté (`npm run format:check`) — bloque le push sinon    |

Comme le repo est un mono-repo, les hooks Husky vivent dans `manssu_frontend-main/.husky/` et sont invoqués avec ce sous-dossier comme cible explicite (Husky v9 ne remonte pas les répertoires parents pour trouver `.git`) ; voir le script `"prepare"` dans `manssu_frontend-main/package.json`.

Si `format:check` échoue au push : lancer `npx prettier --write .` dans `manssu_frontend-main/`, re-commiter, repousser.

---

## Déploiement

`main` est la seule branche connectée aux projets Vercel de production (backend → `apis.manssuetude.com`, frontend → `membres.manssuetude.com`). Un merge dans `main` déclenche automatiquement les deux déploiements. `develop` déploie l'environnement de dev (`dev.membre.manssuetude.com`, `api-dev.manssuetude.com`) ; chaque PR a un déploiement de preview Vercel.
