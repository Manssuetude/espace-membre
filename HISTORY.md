# Historique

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
