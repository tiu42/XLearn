"""The home page of each space: one call each, so a page never fills in piece by piece."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import AuthenticatedUser, CurrentUser, require_roles
from xlearn_core.common.db.session import get_session
from xlearn_core.common.redis import get_redis
from xlearn_core.modules.home import admin, learner, teaching
from xlearn_core.modules.home.schemas import AdminOverview, LearnerHome, TeachingHome

router = APIRouter(tags=["Home"])
Db = Annotated[AsyncSession, Depends(get_session)]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]
Admin = Annotated[CurrentUser, Depends(require_roles("ADMIN"))]


@router.get("/me/home", operation_id="getLearnerHome", response_model=LearnerHome)
async def get_learner_home(user: AuthenticatedUser, db: Db) -> LearnerHome:
    return await learner.get_home(db, user.user_id)


@router.get("/teaching/home", operation_id="getTeachingHome", response_model=TeachingHome)
async def get_teaching_home(user: Instructor, db: Db) -> TeachingHome:
    return await teaching.get_home(db, user)


@router.get("/admin/overview", operation_id="getAdminOverview", response_model=AdminOverview)
async def get_admin_overview(
    _: Admin, db: Db, redis: Annotated[Redis, Depends(get_redis)]
) -> AdminOverview:
    return await admin.get_overview(db, redis)
