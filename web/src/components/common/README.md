# Composants communs (EM-010)

Composants de base de l'Espace Membre, **copiés tels quels dans l'Espace Bureau** (EB-013).
Toute modification d'un composant commun est reportée dans l'autre dépôt **dans la même semaine**.

## Règles

- **Aucune dépendance à l'app.** Ces composants importent React et rien d'autre : ni l'API, ni
  axios, ni TanStack Query, ni le routeur, ni les types ou contextes de l'EM. ESLint le vérifie
  (`.eslintrc.cjs`, `no-restricted-imports`).
- **Aucune icône importée.** Une icône se passe en prop (`ReactNode`), par exemple
  `<Button leftIcon={<i className="fa-solid fa-plus" aria-hidden="true" />}>`.
- **Le style passe par les variables.** Les couleurs, le rayon, la police et la taille des cibles
  sont dans [`tokens.css`](tokens.css), exposés à Tailwind par
  [`tailwindTokens.js`](tailwindTokens.js) (classes `ui-*`, `rounded-ui`, `min-h-target`). La
  refonte visuelle (COM-027) ne change que ces deux fichiers.
- **Mobile d'abord.** Toute cible cliquable fait au moins 44 px (`min-h-target`). La modale
  occupe tout l'écran sur téléphone et respecte les marges de l'iPhone (`env(safe-area-inset-*)`,
  avec `viewport-fit=cover` dans `index.html`). Le texte des champs fait 16 px sur téléphone,
  pour qu'iOS ne zoome pas.
- **Textes en français par défaut.** Ils peuvent être remplacés par les props `*Label` ou
  `labels`.

## Contenu

| Fichier                   | Composants                                                                                                                                                                              |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Button.tsx`              | `Button` : variantes `primary`, `secondary`, `danger` et `ghost` ; tailles `md` et `sm` ; `loading`, `leftIcon`, `rightIcon`, `fullWidth`                                               |
| `Badge.tsx`, `Banner.tsx` | `Badge` ; `Banner` (tons `info`, `success`, `warning`, `danger`, avec `action` et `onDismiss`)                                                                                          |
| `Modal.tsx`               | `Modal` : focus gardé dans la modale puis rendu à la fermeture, fermeture par Échap et par le fond (sauf `dismissible={false}`), page bloquée derrière                                  |
| `Field.tsx`               | `TextField`, `TextArea`, `Select`, `Checkbox` : libellé, aide, erreur liée (`aria-describedby`, `aria-invalid`)                                                                         |
| `States.tsx`              | `EmptyState`, `LoadingState` (indicateur ou squelette), `ErrorState` (bouton « Réessayer »)                                                                                             |
| `Tabs.tsx`                | `Tabs`, `TabPanel` : barre qui défile sur téléphone, flèches du clavier, Début et Fin                                                                                                   |
| `DataView.tsx`            | `DataView` : un seul jeu de données, affiché en tableau triable et filtrable à partir de `md`, en cartes en dessous ; recherche sans accents, filtres par colonne, tri ; états intégrés |

Import : `import { Button, DataView } from "../components/common";`

## Démonstration et tests

- Page `/dev/composants` (`src/pages/dev/ComposantsDemo.tsx`) : chaque composant et ses états,
  avec des données fictives. Visible en local et sur la dev en ligne quand
  `VITE_SHOW_DEV_PAGES=true` (Preview seulement). Absente du build de production.
- Tests : `*.test.tsx` à côté de chaque composant, avec Vitest et Testing Library (`npm test`).

## Copier dans l'EB

Copier le dossier entier, puis :

1. Importer `tokens.css` en tête du CSS global.
2. Étendre le thème Tailwind avec `uiTokens` (voir `tailwind.config.js` de l'EM).
3. Ajouter `viewport-fit=cover` à la balise `viewport`.
4. Ajouter la règle ESLint `no-restricted-imports` du dossier.
5. Si l'EB n'a pas encore de lanceur de tests, ajouter Vitest (`vitest.config.ts` et
   `src/test/setup.ts` de l'EM).
