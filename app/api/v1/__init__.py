from fastapi import APIRouter

from . import (
    admin,
    auth,
    users,
    webhooks,
)

router = APIRouter(
    prefix="/v1",
)
for r in (
    admin.router,
    auth.router,
    users.router,
    webhooks.router,
):
    router.include_router(r)
