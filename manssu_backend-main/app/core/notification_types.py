"""Every kind of notification the app sends, with the text shown in the preferences screen.

A member can turn the email of a type off (the notification still shows in the app). Types marked
mandatory are account and security mails nobody can opt out of."""
from typing import Dict

NOTIFICATION_TYPES: Dict[str, Dict] = {
    "session_reminder_24h": {
        "label": "Rappel avant une séance",
        "description": "Un e-mail la veille de chaque séance à laquelle vous êtes inscrit.",
        "category": "Séances",
        "mandatory": False,
    },
    "session_new": {
        "label": "Nouvelle séance disponible",
        "description": "Un e-mail quand une nouvelle séance est ouverte aux inscriptions.",
        "category": "Séances",
        "mandatory": False,
    },
    "session_feedback_reminder": {
        "label": "Rappel pour donner son avis",
        "description": "Après une séance à laquelle vous avez participé, un rappel pour donner votre avis.",
        "category": "Séances",
        "mandatory": False,
    },
    "poll_created": {
        "label": "Nouveau sondage",
        "description": "Un e-mail quand un sondage est ouvert au vote.",
        "category": "Sondages et questionnaires",
        "mandatory": False,
    },
    "poll_reminder": {
        "label": "Rappel de sondage",
        "description": "Un rappel si vous n'avez pas encore voté à un sondage.",
        "category": "Sondages et questionnaires",
        "mandatory": False,
    },
    "questionnaire_published": {
        "label": "Nouveau questionnaire",
        "description": "Un e-mail quand un questionnaire est publié.",
        "category": "Sondages et questionnaires",
        "mandatory": False,
    },
    "theme_window": {
        "label": "Propositions de thèmes",
        "description": "Ouverture et fermeture de la période de proposition de thèmes.",
        "category": "Thèmes",
        "mandatory": False,
    },
    "theme_poll": {
        "label": "Vote sur les thèmes",
        "description": "Un e-mail quand le vote pour choisir les thèmes est ouvert.",
        "category": "Thèmes",
        "mandatory": False,
    },
    "news_post": {
        "label": "Actualités de l'association",
        "description": "Une publication du Bureau ou d'un chef de commission dans le fil d'actualités.",
        "category": "Actualités",
        "mandatory": False,
    },
    "account_security": {
        "label": "Sécurité du compte",
        "description": "Codes de connexion, suspension ou réactivation du compte, suppression du compte.",
        "category": "Compte",
        "mandatory": True,
    },
    "membership": {
        "label": "Votre adhésion",
        "description": "Accueil, validation et confirmation de votre adhésion.",
        "category": "Compte",
        "mandatory": True,
    },
}


def is_mandatory(type_key: str) -> bool:
    return NOTIFICATION_TYPES[type_key]["mandatory"]
