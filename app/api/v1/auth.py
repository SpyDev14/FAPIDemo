from pydantic import BaseModel
from fastapi import APIRouter

from app.modules.auth import AuthTokens, AuthServiceDep

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginData(BaseModel):
    email: str
    password: str


@router.post("/login")
async def login(
    data: LoginData,
    auth_s: AuthServiceDep,
) -> AuthTokens:
    return await auth_s.login(data.email, data.password)


class RefreshData(BaseModel):
    refresh_token: str


@router.post("/refresh")
async def refresh(
    data: RefreshData,
    auth_s: AuthServiceDep,
) -> AuthTokens:
    return await auth_s.refresh_tokens(data.refresh_token)
