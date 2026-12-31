# Notifications : la cloche de l'EM (COM-013)

Table `public.notifications`, partagée avec l'EB. L'EM affiche les lignes dont `target_app` vaut `em` ou `both`, avec la colonne `link` (page de l'EM). L'EB affiche `eb` et `both`, avec `link_eb`. Chacun ne lit et ne marque que ses propres lignes. Aucun mail ne part d'ici (COM-014).

Routes réservées aux membres (les invités reçoivent 403) :

| Route | Rôle |
| --- | --- |
| `GET /api/v1/notifications` | Les 20 dernières, de la plus récente à la plus ancienne, et `unreadCount`. |
| `POST /api/v1/notifications/{id}/read` | Marque une notification comme lue (204). Celle d'un autre ou destinée à l'EB seule : 404. |
| `POST /api/v1/notifications/read` | « Tout marquer comme lu » : corps `{"until": "<createdAt de la plus récente affichée>"}`. Une notification arrivée entre-temps reste non lue. Répond `{"updated": n}`. |

Un élément : `id`, `domain`, `type`, `title`, `body`, `link`, `readAt`, `createdAt`. `link` est vide quand la notification n'a pas de page de l'EM, ou quand son lien n'est pas un chemin interne (`/...`, jamais `//hôte`). Un paramètre de requête est gardé tel quel, par exemple `?candidature=` du rappel de candidature, que la page ignore.

Quand l'EM écrit pour le Bureau : `notification_service.notify_bureau()`, qui pose `source_app = 'em'`, `target_app = 'eb'` et la page de l'EB dans `link_eb` (chemin interne obligatoire).
