from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    """JSON in camelCase, mapped 1-1 to snake_case columns (8.1)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def storable(value: str) -> str:
    """PostgreSQL text holds neither NUL nor half a surrogate pair."""
    if "\x00" in value or any("\ud800" <= c <= "\udfff" for c in value):
        raise ValueError("characters that cannot be stored")
    return value


# Of a chapter or a lesson.
ContentTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=250),
    AfterValidator(storable),
]
