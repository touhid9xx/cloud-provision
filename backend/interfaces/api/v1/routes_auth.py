"""Authentication endpoints.

* ``POST /auth/register`` - create an account. The first account of a fresh
  installation becomes the admin, because nothing else can mint one.
* ``POST /auth/login`` - exchange credentials for a token pair. Rate limited
  per address.
* ``POST /auth/refresh`` - rotate a refresh token into a fresh pair.
* ``POST /auth/logout`` - revoke the refresh token presented.
* ``GET /auth/me`` - the account behind the bearer token.
* ``GET /auth/users`` - every account, admin only.
"""

# Deliberately no ``from __future__ import annotations`` in this module: the
# rate limiter wraps ``login`` with functools.wraps, and FastAPI then resolves
# string annotations against the *wrapper's* globals (slowapi's module), where
# ``LoginRequest`` does not exist - /openapi.json would fail to build. Real
# annotation objects survive that, so every annotation here is evaluated now.

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status

from backend.application.ports import (
    PasswordHasherPort,
    TokenServicePort,
    UnitOfWorkFactory,
)
from backend.application.use_cases.auth import (
    ActivateUser,
    DisableUser,
    ListUsers,
    LoginUser,
    LogoutUser,
    RefreshTokens,
    RegisterUser,
    SetUserRole,
)
from backend.domain.user import User
from backend.interfaces.deps import (
    get_current_user,
    get_password_hasher,
    get_token_service,
    get_uow_factory,
    require_roles,
)
from backend.interfaces.rate_limit import LOGIN_LIMIT, limiter
from backend.interfaces.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    SetRoleRequest,
    TokenResponse,
    UserListResponse,
    UserResponse,
)

router = APIRouter(tags=["auth"])

#: Built once so the role check is a variable in the signature rather than a
#: call in a default value.
_admin_required = require_roles("admin")


@router.post(
    "/auth/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
)
async def register(
    payload: RegisterRequest,
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    hasher: PasswordHasherPort = Depends(get_password_hasher),
) -> UserResponse:
    user = await RegisterUser(uow_factory=uow_factory, hasher=hasher).execute(
        email=payload.email, password=payload.password
    )
    return UserResponse.from_domain(user)


@router.post(
    "/auth/login",
    response_model=TokenResponse,
    summary="Exchange credentials for a token pair",
)
@limiter.limit(LOGIN_LIMIT)
async def login(
    payload: LoginRequest,
    request: Request,
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    hasher: PasswordHasherPort = Depends(get_password_hasher),
    tokens: TokenServicePort = Depends(get_token_service),
) -> TokenResponse:
    """``request`` is required by the rate limiter, which reads the caller's address."""
    pair = await LoginUser(uow_factory=uow_factory, hasher=hasher, tokens=tokens).execute(
        email=payload.email, password=payload.password
    )
    return TokenResponse.from_pair(pair)


@router.post(
    "/auth/refresh",
    response_model=TokenResponse,
    summary="Rotate a refresh token into a new pair",
)
async def refresh(
    payload: RefreshRequest,
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    tokens: TokenServicePort = Depends(get_token_service),
) -> TokenResponse:
    pair = await RefreshTokens(uow_factory=uow_factory, tokens=tokens).execute(
        refresh_token=payload.refresh_token
    )
    return TokenResponse.from_pair(pair)


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the refresh token presented",
)
async def logout(
    payload: LogoutRequest,
    user: User = Depends(get_current_user),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
    tokens: TokenServicePort = Depends(get_token_service),
) -> Response:
    await LogoutUser(uow_factory=uow_factory, tokens=tokens).execute(
        user=user, refresh_token=payload.refresh_token
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/auth/me", response_model=UserResponse, summary="The account behind this token")
async def me(user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.from_domain(user)


@router.get(
    "/auth/users",
    response_model=UserListResponse,
    summary="Every account (admin only)",
)
async def list_users(
    _admin: User = Depends(_admin_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> UserListResponse:
    users = await ListUsers(uow_factory=uow_factory).execute()
    return UserListResponse(users=[UserResponse.from_domain(account) for account in users])


@router.post(
    "/auth/users/{user_id}/role",
    response_model=UserResponse,
    summary="Assign a role to an account (admin only)",
)
async def set_user_role(
    user_id: UUID,
    payload: SetRoleRequest,
    admin: User = Depends(_admin_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> UserResponse:
    updated = await SetUserRole(uow_factory=uow_factory).execute(
        actor_id=admin.id, user_id=user_id, role=payload.role
    )
    return UserResponse.from_domain(updated)


@router.post(
    "/auth/users/{user_id}/disable",
    response_model=UserResponse,
    summary="Disable an account (admin only)",
)
async def disable_user(
    user_id: UUID,
    admin: User = Depends(_admin_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> UserResponse:
    updated = await DisableUser(uow_factory=uow_factory).execute(actor_id=admin.id, user_id=user_id)
    return UserResponse.from_domain(updated)


@router.post(
    "/auth/users/{user_id}/activate",
    response_model=UserResponse,
    summary="Re-enable an account (admin only)",
)
async def activate_user(
    user_id: UUID,
    admin: User = Depends(_admin_required),
    uow_factory: UnitOfWorkFactory = Depends(get_uow_factory),
) -> UserResponse:
    updated = await ActivateUser(uow_factory=uow_factory).execute(
        actor_id=admin.id, user_id=user_id
    )
    return UserResponse.from_domain(updated)
