"""Default content of the editable emails. Admins can change them (see EmailTemplateService); until
they do, these texts are used. Placeholders: {{first_name}}, {{last_name}}, {{app_url}}."""

WELCOME_MEMBER = "welcome_member"
WELCOME_CONFIRMED = "welcome_confirmed"

PLACEHOLDERS = ("first_name", "last_name", "app_url")

DEFAULT_TEMPLATES = {
    WELCOME_MEMBER: {
        "label": "Accueil : passage d'invité à membre",
        "subject": "Bienvenue chez Manssuétude, {{first_name}}",
        "body": (
            "Bonjour {{first_name}},\n\n"
            "La commission Intégration a validé votre arrivée : vous êtes désormais membre de l'association "
            "Manssuétude. Merci de votre présence parmi nous.\n\n"
            "Votre compte donne maintenant accès à l'ensemble de l'Espace Membre : {{app_url}}\n\n"
            "Les responsables vont confirmer votre adhésion et vous écriront très prochainement pour vous "
            "indiquer les règles applicables, le démarrage exact de votre cotisation et les liens utiles.\n\n"
            "À très bientôt,\n"
            "L'équipe Manssuétude"
        ),
    },
    WELCOME_CONFIRMED: {
        "label": "Accueil : adhésion confirmée",
        "subject": "Votre adhésion à Manssuétude est confirmée",
        "body": (
            "Bonjour {{first_name}},\n\n"
            "Votre adhésion à l'association Manssuétude est confirmée.\n\n"
            "Pour bien démarrer, retrouvez dans l'Espace Membre ({{app_url}}) le règlement intérieur, les "
            "commissions auxquelles vous pouvez candidater, les espaces de discussion et les ressources "
            "de l'association.\n\n"
            "Les règles applicables, la date exacte de démarrage de votre cotisation et les liens utiles "
            "vous sont précisés par l'équipe dans ce message ou en pièce jointe.\n\n"
            "Bienvenue,\n"
            "L'équipe Manssuétude"
        ),
    },
}
