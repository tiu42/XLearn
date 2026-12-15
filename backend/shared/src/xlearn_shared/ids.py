"""UUID v7 ids (7.1): time-ordered, so B-tree indexes do not fragment."""

import uuid

import uuid_utils


def uuid7() -> uuid.UUID:
    return uuid.UUID(bytes=uuid_utils.uuid7().bytes)
