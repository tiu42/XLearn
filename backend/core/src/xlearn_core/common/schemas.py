from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class ApiModel(BaseModel):
    """JSON in camelCase, mapped 1-1 to snake_case columns (8.1)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
