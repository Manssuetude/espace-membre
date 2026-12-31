## Awards API Documentation

> **À lire avec [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md).** Depuis EM-026, l'EM ne garde
> que le côté membre des Awards : propositions, vote, palmarès et trophées. L'organisation
> (calendrier, prix, révélations, clôture des nominations, finalistes, cérémonie, publication,
> remise à zéro) est dans l'Espace Bureau. Ne pas ajouter de route d'organisation ici.

Base URL: `/api/v1/awards` (édition en cours) · `/api/v1/award-wins` (trophées, permanents).

Toutes les routes demandent un jeton (`Authorization: Bearer …`), sauf le cron.

### Overview

Chaque année, une édition traverse 6 phases réglées par l'EB dans `award_settings` :

```
teasing → nominations → sélection des finalistes → vote → cérémonie → palmarès
```

**Une édition par année.** Chaque prix porte son année (`award_categories.edition_year`, la même
que `award_settings.edition_year`). L'EM ne travaille que sur l'édition en cours : `/categories`,
les propositions et le vote. Un prix d'une autre année y répond 404.

`GET /palmares` renvoie les prix publiés de **toutes** les éditions, la plus récente d'abord, avec
leur année et leurs lauréats (sans score). Les trophées (`user_award_wins`,
`GET /api/v1/award-wins/...`) gardent aussi toutes les éditions.

### Routes

| Route | Rôle |
|---|---|
| `GET /categories`, `GET /categories/{id}` | Prix de l'édition en cours, avec la phase, les propositions et le vote du membre, et les finalistes (sans score) pendant le vote |
| `POST /categories/{id}/nominations`, `DELETE /categories/{id}/nominations/{nominee_id}` | Proposer ou retirer un candidat, pendant les nominations |
| `POST /categories/{id}/vote` | Voter une fois, pendant le vote |
| `GET /palmares` | Prix publiés de toutes les éditions |
| `GET /settings` | Calendrier de l'édition, en lecture |
| `GET /cron/tick` (et l'ancien alias `/cron/reminder`) | Cron Vercel, protégé par `CRON_SECRET` |

Tout le monde a la même vue, organisateurs compris : la vue des organisateurs (candidats,
nombre de propositions, voix) est dans l'EB.

### Réglages (`award_settings`)

L'EB crée et modifie la ligne `award_settings`. Tant qu'elle n'existe pas, l'EM lit des valeurs
par défaut sans rien écrire (année en cours, aucun jalon, mails à `off`) : l'édition n'a pas
commencé.

### Les phases

| Champ | Phase ouverte |
|---|---|
| `teasing_start_at` | Teasing (révélation progressive des prix) |
| `nomination_start_at` → `nomination_end_at` | Nominations (propositions des membres) |
| `nomination_end_at` → `vote_start_at` | Sélection des finalistes (dans l'EB) |
| `vote_start_at` → `vote_end_at` | Vote |
| après `vote_end_at` | Cérémonie |
| après publication | Palmarès |

La phase globale (`not_started / teasing / nomination / selection / vote / ceremony_pending /
published`) est calculée par `AwardService._compute_edition_phase()`. Un jalon non renseigné ne
bloque jamais en amont : si `teasing_start_at` est vide et que `nomination_start_at` est passé,
la phase est `nomination`.

### Teasing : retrait des champs, pas masquage

Pendant le teasing, `GET /categories` renvoie `name`, `icon` et `description` à `null` tant que
`reveal_at` du prix n'est pas passé : ces champs sont **retirés côté serveur**. `revealed`,
`revealAt`, `revealNumber` et `isNew` donnent l'état de la révélation.

### Prix des commissions

Un prix dont la cible est `commission` n'a pas de propositions : toute commission active est
finaliste d'office. Tant que personne n'a voté, la lecture de `/categories` aligne ses candidats
(`award_candidates`) sur les commissions actives. L'EB fait de même (`add_commissions`).

### Votes

Un vote est une ligne de `award_votes`, écrite par l'EM. Aucun score n'est renvoyé par l'EM : les
voix se comptent dans l'EB. La colonne `award_candidates.votes` (table de l'EB) n'est ni lue ni
écrite par l'EM.

### E-mails

Les annonces des phases (teasing, nominations, vote) et le rappel J-1 partent de `/cron/tick`
seulement si `AWARDS_CRON_EMAILS_ENABLED=true` (désactivé par défaut, EM-024) et selon
`award_settings.email_mode` (`off`, `test` pour les super admins seulement, `on`). Le cron purge
toujours les sessions terminées (EM-008). Le mail « résultats publiés » est parti avec la
publication (EM-026) : voir « Mails suspendus » dans le README.

### Tests

`tests/test_awards.py`, `tests/test_awards_editions.py`, `tests/test_em024_awards_cron_votes.py`
et `tests/test_em026_awards.py` (réglages lus sans être créés, routes d'organisation retirées).
La règle de la capacité `manage_awards` reste testée dans `tests/test_eb010_commissions.py`.
