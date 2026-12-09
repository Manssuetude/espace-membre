"""Forms every member must accept to keep using the Espace Membre.

Today only the image rights acknowledgement. To require another one, add an entry here: everybody
is asked on their next request. To ask everyone again after a text change, raise its version
(acceptances are kept per version, so the history stays)."""
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class RequiredForm:
    key: str
    label: str
    text: str
    version: int = 1


REQUIRED_FORMS: List[RequiredForm] = [
    RequiredForm(
        key="image_rights",
        label="Droit à l'image",
        text=(
            "J'ai pris connaissance de la politique de l'association sur le droit à l'image : des photographies "
            "et des vidéos peuvent être réalisées pendant les séances et utilisées par Manssuétude, dans les "
            "conditions du règlement intérieur. Je peux à tout moment refuser la photo ou la vidéo depuis mon profil."
        ),
        version=1,
    ),
]


def get_form(key: str):
    return next((form for form in REQUIRED_FORMS if form.key == key), None)
