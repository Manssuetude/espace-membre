## Awards API Documentation

> **v1. À lire avec [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md).** Ce guide décrit l'API actuelle (v1). En v2, les routes d'administration (`admin`, `super_admin`) partent dans l'Espace Bureau et sont retirées de l'EM au fil d'EM-026 : ne pas les étendre ni en ajouter. Écart v2 : côté membre, il ne reste que nominations, votes et résultats ; la gestion des Awards part dans l'EB.

Base URL: `/api/v1/awards` (temporary tables, read below) · `/api/v1/award-wins` (permanent).

All endpoints require authentication via Bearer token in the `Authorization` header.

### Overview

Les Awards sont une fonctionnalité **permanente** de l'Espace Membre : chaque année,
une édition traverse 6 phases pilotées par un calendrier global unique
(`award_settings`) :

```
teasing → nominations → sélection des finalistes → vote → cérémonie → palmarès
```

**Une édition par année.** Chaque prix porte son année (`award_categories.edition_year`,
la même que `award_settings.edition_year` de son édition ; les prix existants sont de
2026). L'EM ne travaille que sur l'édition en cours, celle de l'année des réglages :
`/categories`, les nominations, le vote, la cérémonie et la publication. Un prix d'une
autre année y répond 404. Un nouveau prix prend l'année des réglages.

L'année de l'édition (`award_settings.edition_year`) se change dans l'Espace Bureau seulement
(EB-036) : `PATCH /settings` répond 400 si `editionYear` diffère de l'année en cours, et ne
modifie rien. L'écran d'admin v1 l'affiche en lecture seule.

`GET /palmares` renvoie les prix publiés de **toutes** les éditions, la plus récente
d'abord, avec leur année et leurs lauréats (sans score). Les trophées
(`user_award_wins`, `GET /api/v1/award-wins/...`) gardent aussi toutes les éditions,
avec leur année.

`POST /reset-all` (super admin uniquement) ne remet à zéro que l'édition en cours :
nominations, candidats, votes et lauréats de ses prix, et ses trophées. Les éditions
passées et leur palmarès sont gardés. Les gains sont copiés dans `user_award_wins`
(table **permanente**), ce qui permet aux badges de survivre d'une édition à l'autre.

### Roles

- **Admin / Super Admin** (`role` sur `User`) : accès complet au pilotage.
- **Commission avec la capacité `manage_awards`** (EB-010) : les membres actuels
  (`left_at` vide) et le responsable (`leader_id`) d'une commission `active` qui a la
  capacité `manage_awards` non révoquée (`public.commission_permissions`, donnée par le
  Bureau dans l'EB) ont les mêmes droits de pilotage qu'un admin sur les Awards, **sans**
  devenir admin ailleurs dans l'Espace Membre. Le nom de la commission ne compte pas :
  la renommer ne change rien. Vérifié par `can_manage_awards()`
  (`app/services/award_service.py`) et exposé au frontend via `GET /am-i-award-manager`.
- **Super Admin uniquement** : `POST /reset-all`.
- **Tout membre authentifié** (y compris invité) : lecture des catégories, proposition
  de candidats, vote.

### Les 6 phases (calendrier global, `award_settings`)

| Champ | Phase ouverte |
|---|---|
| `teasing_start_at` | Teasing (révélation progressive des catégories) |
| `nomination_start_at` → `nomination_end_at` | Nominations (propositions des membres) |
| `nomination_end_at` → `vote_start_at` | Sélection des finalistes (l'organisateur construit la liste finale) |
| `vote_start_at` → `vote_end_at` | Vote |
| après `vote_end_at` | Cérémonie (préparation puis mode plein écran) |
| après publication | Palmarès |

À partir de `nomination_end_at`, les nominations sont considérées comme
clôturées automatiquement pour la sélection des finalistes. L'organisateur
peut également les clôturer manuellement avant cette date.

La phase globale (`AwardEditionPhase` : `not_started / teasing / nomination /
selection / vote / ceremony_pending / published`) est calculée par
`AwardService._compute_edition_phase()` et pilote l'en-tête membre, la frise
admin et la carte tableau de bord. **Un jalon non renseigné ne bloque jamais en
amont** : si `teasing_start_at` est vide mais que `nomination_start_at` est déjà
passé (cas d'une édition démarrée avant l'ajout de ce champ), la phase saute
directement à `nomination` plutôt que de rester bloquée sur `not_started`.

Le statut par catégorie (`AwardCategoryStatus`) reste indépendant : `nomination /
curation / vote_scheduled / vote_open / awaiting_ceremony / results_published`.

### Teasing : retrait des champs, pas masquage

Pendant la phase teasing, `GET /categories` renvoie pour les non-organisateurs
`name`, `icon`, `description` à `null` tant que `reveal_at` de la catégorie n'est
pas passé — ces champs sont **retirés côté serveur**, jamais juste masqués côté
front. `revealed`, `revealAt`, `revealNumber`, `isNew` indiquent l'état de
révélation. `POST /categories/distribute-reveals` répartit les dates de
révélation également entre `teasing_start_at` et `nomination_start_at`.

### Aucune fuite de votes avant publication

`candidates` (organisateurs) et `finalists` (membres) ne portent jamais
`votes`/`percentage` tant que `category.results_published_at` est vide — **y
compris pour les organisateurs** sur `GET /categories`. Les votes réels ne sont
exposés aux organisateurs que sur les routes dédiées à la cérémonie
(`GET /ceremony/preparation`, pour trancher les égalités).

### Cérémonie

1. `GET /ceremony/preparation` : liste les catégories en attente de cérémonie
   (vote clos, liste finale non publiée), avec les votes réels et un indicateur
   `tie`.
2. `PUT /ceremony/preparation` : enregistre l'ordre de passage (`ceremonyOrder`)
   et résout les égalités (`co_winners` ou `winner` désigné). Sans égalité, le
   gagnant est déduit et enregistré automatiquement. Réécrit `award_winners`
   depuis zéro à chaque sauvegarde (idempotent).
3. `GET /ceremony` : flux plein écran, trié par `ceremonyOrder`. 409 si une
   égalité reste non tranchée.
4. `POST /publish-all-results` : publication groupée (plus de publication par
   catégorie). 400 si une égalité reste non tranchée. Copie chaque gagnant dans
   `user_award_wins` (idempotent par nom + année + cible), avec `isCoWinner` à
   `true` si plusieurs gagnants pour la catégorie.

### E-mails (3 positions, `award_settings.email_mode`)

- `off` : aucun envoi.
- `test` : envoyés uniquement aux super admins actifs, objet préfixé `[TEST]`.
- `on` : envoyés aux membres actifs concernés.

5 e-mails : teasing commencé, nominations ouvertes, vote ouvert, rappel J-1
avant la clôture du vote, résultats publiés. Chacun est envoyé **une seule fois**
par édition, grâce à un horodatage dédié (`teasing_email_sent_at`,
`nominations_open_email_sent_at`, `vote_open_email_sent_at`, `reminder_sent_at`)
vérifié par `POST /cron/tick`, appelé une fois par jour par le cron Vercel.

**Depuis EM-024, le cron de l'EM n'envoie plus ces mails automatiques** (annonces des phases et
rappel J-1) : l'Espace Bureau gère le calendrier des Awards (EB-036). Ils ne partent que si
`AWARDS_CRON_EMAILS_ENABLED=true`, désactivé par défaut ; sinon `/cron/tick` répond
`{"skipped": "awards cron emails disabled"}` sans rien écrire dans `award_settings`, et purge
toujours les sessions terminées (EM-008). Les envois manuels de l'admin v1 ne changent pas.

### Décompte des votes

Un vote est une ligne de `award_votes` (écrite par l'EM). Les voix, les pourcentages, les
égalités de la préparation et la cérémonie se comptent sur `award_votes` (EM-024). La colonne
`award_candidates.votes` (table de l'EB) n'est plus ni lue ni écrite par l'EM.

### Data Models

- **Par édition (`reset-all` ne vide que l'édition en cours)** : `AwardCategory` (`edition_year`), `AwardNomination`,
  `AwardCandidate`, `AwardVote`, `AwardWinner`, les horodatages de
  `AwardSettings` (hors `edition_year`, `ceremony_session_id`, `email_mode`,
  conservés comme configuration de l'événement plutôt que comme état de test).
- **Permanent** : `UserAwardWin` (`award_name`/`award_icon` copiés, pas de FK vers
  `AwardCategory`, pour survivre à sa suppression). Un gagnant peut être un
  membre (`user_id`) ou une commission (`commission_id`), jamais les deux.

### Tests

`tests/test_awards.py` tourne contre une base Postgres locale **dédiée**
(`manssu_test`), jamais contre la base de développement/production :

```bash
createdb manssu_test        # une fois
pytest tests/test_awards.py -v
```

Couvre : droits (commission avec `manage_awards` = organisateur, membre lambda = 403 ; détail dans `tests/test_eb010_commissions.py`), retrait des
champs en teasing, validation du calendrier, top 3 + égalité au seuil des
nominations, absence de fuite des votes avant publication, préparation de la
cérémonie (résolution auto si pas d'égalité, blocage si égalité non tranchée),
publication (co-lauréats, idempotence, année), e-mails (3 modes, cron envoyé
une seule fois par jalon). `tests/test_em024_awards_cron_votes.py` : interrupteur des mails du
cron et décompte sur `award_votes`.
