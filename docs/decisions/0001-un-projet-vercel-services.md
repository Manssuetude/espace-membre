# 0001 · Un seul projet Vercel en Services pour l'Espace Membre

- **Statut :** acceptée (EM-066)
- **Date :** 2026-12-29
- **Décideurs :** Wilfried
- **Modèle :** [décision 0013 de l'Espace Bureau](https://github.com/Manssuetude/Espace-Bureau/blob/develop/docs/decisions/0013-un-projet-vercel-services.md)

## Contexte

La v1 de l'EM tourne sur deux projets Vercel : le front (`web/`, `membres.manssuetude.com`) et
l'API (`api/`, `apis.manssuetude.com`). Il y a donc deux projets à régler, deux domaines par
environnement, des variables en double et du CORS entre le front et l'API. L'EB a choisi un seul
projet en mode **Services** (décision 0013), qui marche en dev depuis le 28/12.

## Décision

Un nouveau projet Vercel, `espace-membre`, en mode Services, décrit par le
[`vercel.json`](../../vercel.json) de la racine. C'est la même forme que l'EB :

- service `web` (dossier `web/`, Vite), qui reçoit tout ce qui ne commence pas par `/api` ;
- service `api` (dossier `api/`, FastAPI, `app.main:app`, 60 s au plus par requête), qui reçoit
  `/api/...` ;
- région `dub1`, et la tâche planifiée `GET /api/v1/awards/cron/tick` (production seulement).

Vercel transmet à FastAPI le chemin complet, **préfixe `/api` compris**. Les routes de l'EM
commencent déjà par `/api/v1`. S'y ajoutent `/api/health` et `/api/v1/health`, ainsi que
`/api/docs` hors production. Le front appelle l'API en relatif, sur la même adresse :
`VITE_BACKEND_URL` et `CORS_ORIGINS` ne servent plus qu'en local et pour les projets v1. L'API
se connecte avec `em_api` par le transaction pooler (port 6543), sans pool côté API
(`NullPool`). Python est figé à 3.12 (`api/.python-version`).

```mermaid
flowchart LR
  N[Navigateur] --> D[dev.membre.manssuetude.com]
  D -->|/api/...| A[service api : FastAPI]
  D -->|tout le reste| W[service web : Vite, fichiers construits]
  A -->|em_api, pooler 6543| DB[(Supabase manssuetude-dev)]
```

Deux réglages restent dans le tableau de bord, pas dans `vercel.json`. Ce sont des leçons de
l'EB :

- **Ignored Build Step** : avec `services`, un `ignoreCommand` dans `vercel.json` a fait sauter
  l'installation des dépendances de l'API dans l'EB (« No module named 'fastapi' », PR #10 de
  l'EB). Un test (`api/tests/test_vercel_services.py`) refuse toute réapparition.
- **Repli SPA** : il passe par une règle de `services.web.rewrites`, et non plus par les
  `rewrites` de la racine, qui ne font que choisir le service (`/api/(.*)` vers `api` en premier,
  puis `/(.*)` vers `web`). En mode Services, le repli de la racine vers `index.html` ne servait
  pas les adresses profondes (404 de Vercel sur `/auth/login`, constaté le 30/12). La règle du
  service ne réécrit que les adresses sans extension : un fichier absent (`/assets/inexistant.js`)
  renvoie un vrai 404, pas du HTML. Détails et vérification : README, « Repli SPA ».

## La v1 ne change pas

Les deux anciens projets (`espace-membre-front` pour le front et `espace-membre-back` pour l'API) continuent de servir la v1 depuis
`main`. Rien de leurs réglages ne change. `api/vercel.json` et `web/vercel.json` restent dans le
dépôt : ces projets les lisent depuis leur Root Directory, et le projet Services les ignore.
L'ancien projet de dev ne construit plus `develop` depuis le renommage des dossiers (PR #40) ;
le nouveau projet le remplace.

**Déploiements v1 coupés sur `develop` (EM-083).** Le Root Directory des deux projets v1 est
encore `manssu_frontend-main/` et `manssu_backend-main/`. Ces dossiers n'existaient plus sur
`develop`, donc chaque push y créait deux déploiements v1 en échec, comptés dans la limite de
100 déploiements par jour. Sur `develop`, chacun de ces dossiers ne contient plus qu'un
`vercel.json` avec `"git": { "deploymentEnabled": false }` : Vercel ne crée plus de déploiement
v1 pour `develop` ni pour ses branches, sans qu'on touche aux réglages des projets. Le projet
Services ne lit pas ces dossiers. **Supprimer `manssu_frontend-main/` et `manssu_backend-main/`
de `develop` avant de fusionner `develop` dans `main`** : sinon, ils couperaient aussi les
déploiements de la prod v1.

**À la mise en production**, deux choix possibles. Le premier : passer la prod sur ce projet,
avec les domaines de prod, et arrêter les deux anciens projets. Le second : garder les anciens
projets, et changer leur Root Directory en `api` et `web` le jour de la fusion de `develop` dans
`main` (voir [`docs/DEV_V2.md`](../DEV_V2.md)). On décide avant la mise en production, au vu de
la dev.

## Mode bêta et repli

Services est **en bêta** chez Vercel. Le repli est le même que dans l'EB : **revenir à deux
projets** (`web` et `api`), **sans changer le code**.

- Root Directory `web` et `api` ; leurs `vercel.json` existent déjà.
- `VITE_BACKEND_URL` dans le projet `web` : l'origine de l'API (par exemple
  `https://api-dev.membre.manssuetude.com`, sans `/api`), puis redéployer, car elle est lue au
  build.
- `CORS_ORIGINS` dans le projet `api` : l'origine du front.
- Un deuxième domaine et un deuxième `CNAME` par environnement.

## Options écartées

- **Garder deux projets pour la v2** : deux fois plus de réglages, du CORS, et une topologie
  différente de celle de l'EB. C'est le repli si Services ne tient pas.
- **Modifier les anciens projets au lieu d'en créer un** : ils servent la prod v1 depuis `main`.
  Les toucher pendant le développement de la v2 ferait courir un risque à la prod.
