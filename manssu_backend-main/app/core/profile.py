"""Rules of the member profile: required fields and who can see which field.

Visibility is set field by field by each member (not one global switch). Three audiences:
  private  the person and the admins only
  bureau   plus the members of the Bureau commission
  members  every member
Admins always see everything. The emergency contact is outside this setting: only the person, the
Bureau and the admins ever see it."""
from typing import Dict, List

# Fields a member can open up or close, with the default applied until they choose
DEFAULT_VISIBILITY: Dict[str, str] = {
    "phone": "private",
    "email": "members",
    "dateOfBirth": "members",
    "jobTitle": "members",
    "socialLinks": "members",
    "skills": "members",
}
VISIBILITY_FIELDS = tuple(DEFAULT_VISIBILITY)
AUDIENCES = ("private", "bureau", "members")

# Required to keep using the Espace Membre: API name -> user model attribute
REQUIRED_FIELDS: Dict[str, str] = {
    "phone": "phone",
    "dateOfBirth": "date_of_birth",
    "emergencyContactName": "emergency_contact_name",
    "emergencyContactPhone": "emergency_contact_phone",
}

MAX_SKILLS = 30
MAX_SKILL_LENGTH = 60
SOCIAL_LINK_TYPES = ("linkedin", "website", "twitter", "instagram", "github", "other")
MAX_SOCIAL_LINKS = 8


def missing_required_fields(user) -> List[str]:
    """API names of the required fields still empty, in a stable order."""
    missing = []
    for api_name, attribute in REQUIRED_FIELDS.items():
        value = getattr(user, attribute, None)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(api_name)
    return missing


def effective_visibility(user) -> Dict[str, str]:
    """The member's choices over the defaults, only for known fields and audiences."""
    chosen = user.field_visibility or {}
    return {
        field: chosen[field] if chosen.get(field) in AUDIENCES else default
        for field, default in DEFAULT_VISIBILITY.items()
    }
