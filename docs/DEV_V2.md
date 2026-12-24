# Développement de la v2 — branche `develop`

## Règles

- **`main` est la branche stable.** Chaque merge sur `main` part en production (Vercel). Aucune PR v2 ne cible `main`.
- **Toute la v2 se fait sur `develop`.** Ouvrir les PR vers `develop` (backend et frontend). La CI tourne sur chaque PR.
- **La v2 est livrée en une seule fois** : `develop` → `main`, uniquement après les tests complets en préprod et la recette avec les commissions. Pas de livraison par petits blocs.
- **Aucun secret dans le dépôt** (il est public) : ni dans le code, ni dans un commit, une issue ou une PR. Les clés sont transmises à part, par un canal sécurisé.
- **Jamais les accès de production** en dev ou en préprod : base, clé Resend et bucket R2 sont dédiés.

## Environnements

| | Base de données | Branche | Usage |
|---|---|---|---|
| Production | Supabase `espace-membre` | `main` | Membres réels — interdit en dev |
| Dev / préprod | Supabase `jntenxczjjdrvcbwpylh` | `develop` | Développement et tests de la v2 |
| Local | Postgres local | — | Tests automatisés (`pytest`) |

## Démarrer

### Backend (`manssu_backend-main/`)

```bash
cp .env.dev.example .env          # puis remplir les valeurs <...> (transmises à part)
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head              # applique les migrations sur la base dev
uvicorn app.main:app --reload     # http://localhost:8000/docs
```

Tests, sur une base Postgres locale dédiée (jamais la base dev ou prod) :

```bash
createdb manssu_test
pytest
```

### Frontend (`manssu_frontend-main/`)

```bash
cp .env.example .env              # VITE_BACKEND_URL=http://127.0.0.1:8000
npm install
npm run dev                       # http://localhost:5173
npm run build && npm run lint     # ce que vérifie la CI
```

## Migrations

- Toute évolution de schéma passe par une révision Alembic (`alembic revision --autogenerate -m "..."`), relue avant d'être commitée.
- Elles sont appliquées sur la base **dev** pendant le développement, puis sur la production **une seule fois**, au moment de la livraison de la v2 (voir `docs/RELEASE_V2.md` sur la branche v2).

## Livraison de la v2

1. Tout est mergé sur `develop`, la CI est verte.
2. Tests complets en préprod avec les vraies clés de préprod : e-mails, uploads R2, parcours invité → membre, etc.
3. Recette avec chaque commission.
4. PR `develop` → `main`, relue puis mergée par un mainteneur → déploiement en production.
