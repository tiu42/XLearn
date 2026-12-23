"""The department tree as courses (Q-13) and exams (UC-20 step 4) target it: a department
reaches the people in it and in every department below it."""

from __future__ import annotations

import uuid

from sqlalchemy import Select, select

from xlearn_core.common.db.models.core import Department, User


def own_and_above(user_id: uuid.UUID, name: str = "own_and_above") -> Select[tuple[uuid.UUID]]:
    """Ids of the user's department and every one above it: the departments whose
    targeting reaches the user. ``name`` keeps two of them apart in one statement."""
    own = (
        select(Department.id, Department.parent_id)
        .join(User, User.department_id == Department.id)
        .where(User.id == user_id)
        .cte(name, recursive=True)
    )
    # UNION, not UNION ALL: a cycle in the department tree must not loop forever.
    tree = own.union(
        select(Department.id, Department.parent_id).join(own, Department.id == own.c.parent_id)
    )
    return select(tree.c.id)


def with_below(department_id: uuid.UUID) -> Select[tuple[uuid.UUID]]:
    """Ids of the department and every one below it."""
    root = (
        select(Department.id)
        .where(Department.id == department_id)
        .cte("with_below", recursive=True)
    )
    tree = root.union(select(Department.id).join(root, Department.parent_id == root.c.id))
    return select(tree.c.id)
