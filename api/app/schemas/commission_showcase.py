"""Showcase of a commission (EB-024), read in the views of the Espace Bureau."""
from typing import List, Optional

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ShowcaseMedia(_Camel):
    """A Drive link, in display order."""

    title: str
    url: str


class ShowcaseObjective(_Camel):
    """An objective of the commission, without its review (the view does not give it)."""

    id: str
    year: int
    title: str
    status: str


class CommissionShowcase(_Camel):
    """What the commission does, its media and its objectives. Empty when the EB has none."""

    activities: Optional[str] = None
    media: List[ShowcaseMedia] = []
    objectives: List[ShowcaseObjective] = []
