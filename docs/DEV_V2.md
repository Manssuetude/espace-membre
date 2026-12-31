# Développement de la v2 — branche `develop`

Architecture de la v2 (rôle de l'EM, environnements, qui écrit quoi) : [`ARCHITECTURE.md`](ARCHITECTURE.md).

## Règles

- **`main` est la branche stable.** Chaque merge sur `main` part en production (Vercel). Aucune PR v2 ne cible `main`.
- **Toute la v2 se fait sur `develop`.** Ouvrir les PR vers `develop` (backend et frontend). La CI tourne sur chaque PR.
- **La v2 est livrée en une seule fois** : `develop` → `main`, uniquement après les tests complets sur la dev, la répétition de la mise en production sur une copie jetable de la prod et la recette avec les commissions. Il n'y a pas de préproduction. Pas de livraison par petits blocs.
- **Aucun secret dans le dépôt** (il est public) : ni dans le code, ni dans un commit, une issue ou une PR. Les clés sont transmises à part, par un canal sécurisé.
- **Jamais les accès de production** en dev : base, clé Resend et bucket R2 sont dédiés.

## Environnements

| | Base de données | Branche | Usage |
|---|---|---|---|
| Production | Supabase `espace-membre` | `main` | Membres réels — interdit en dev |
| Dev | Supabase `manssuetude-dev` (`jntenxczjjdrvcbwpylh`) | `develop` | Développement et tests de la v2 (`dev.membre.manssuetude.com`, `api-dev.manssuetude.com`) |
| Local | Postgres local | — | Tests automatisés (`pytest`) |

## Démarrer

Installation de zéro, lancement, tests et données de test : README,
[« Installation locale (de zéro) »](../README.md#installation-locale-de-zéro). Les valeurs du
`.env` sont à demander à Wilfried (`api/.env.example` et `web/.env.example` les listent, sans
valeurs). Ne pas lancer `alembic upgrade` sur la base de dev : les migrations sont appliquées par
Wilfried.

## Migrations

Règles, application en dev pas à pas, production et garde-fou : section [« Migrations » du README](../README.md#migrations). En bref : une migration par PR, appliquée sur la base **dev** par son auteur après fusion dans `develop`, et sur la production **uniquement par Wilfried**, le jour de la livraison de la v2.

## Livraison de la v2

1. Tout est mergé sur `develop`, la CI est verte.
2. Tests complets sur la dev, avec ses clés dédiées : e-mails, uploads R2, parcours invité → membre, etc.
3. Répétition de la mise en production (sauvegarde, migrations, reprise des données) sur une copie jetable de la prod.
4. Recette avec chaque commission.
5. **Avant la fusion (EM-083)** : supprimer `manssu_frontend-main/` et `manssu_backend-main/` de `develop` avant de fusionner `develop` dans `main`. Ces deux dossiers ne contiennent qu'un `vercel.json` qui coupe les déploiements des projets v1 (`espace-membre-front` et `espace-membre-back`, dont le Root Directory pointe encore sur eux) ; arrivés sur `main`, ils couperaient aussi les déploiements de la prod v1.
6. Le jour de la mise en production, Wilfried fusionne `develop` dans `main` et applique les migrations sur la prod, après sauvegarde → déploiement en production.
   **Dossiers renommés (EM-066)** : `main` reçoit alors `api/` et `web/` à la place de `manssu_backend-main/` et `manssu_frontend-main/`. Avant la fusion, soit la prod est déjà servie par le projet Vercel en Services (EM-066), soit le Root Directory des deux projets de prod v1 passe à `api` et `web` le même jour, sinon leurs déploiements échouent.
