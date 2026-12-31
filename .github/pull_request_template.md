<!-- Une PR de tâche vise sa série (serie/<nom-court>) ; seule la PR de fin de série vise develop, avec [deploy] dans son titre. Conventions : CONTRIBUTING.md -->

## Tâche

Identifiant du backlog (EM-xxx, EB-xxx ou COM-xxx) :

<!-- Plusieurs petites tâches dans une PR : les lister ici. -->

## Ce qui change

<!-- Quoi et pourquoi, en quelques lignes. Application(s) concernée(s) : api, web, ou les deux. -->

## Migration

- [ ] Oui : révision Alembic `<id>` incluse ; `docs/schema-workspace/` mis à jour si une table partagée change ; commande à lancer en dev donnée ci-dessous. Wilfried l'applique en dev, et la PR attend son application (CONTRIBUTING, section 4).
- [ ] Non

## Tests

<!-- Tests lancés et résultats : pytest (propriétaire et em_api), alembic check, test SQL d'em_api, npm run lint / test / build. Vérifications manuelles faites. -->

## Captures d'écran

<!-- Si un écran change : avant / après, sans donnée réelle de membre. Sinon : « Aucun écran modifié ». -->
