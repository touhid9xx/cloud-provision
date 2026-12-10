"""FastAPI dependencies.

Every dependency reads from ``app.state``, which the composition root has
populated at startup. Nothing is constructed here: this module never imports
infrastructure or composition, only the application layer and the domain.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.application.ports import (
    ContainerPort,
    HealthPort,
    LlmAdapterPort,
    PasswordHasherPort,
    TerraformExecutorPort,
    TokenServicePort,
    UnitOfWorkFactory,
)
from backend.application.use_cases.auth import GetCurrentUser
from backend.core.config import Settings
from backend.domain.exceptions import ForbiddenError, TokenInvalidError
from backend.domain.user import Role, User

#: ``auto_error=False`` so a missing header reaches our own 401 (the error
#: envelope) instead of the framework's bare 403.
bearer_scheme = HTTPBearer(auto_error=False)


def get_container(request: Request) -> ContainerPort:
    return cast(ContainerPort, request.app.state.container)


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_uow_factory(request: Request) -> UnitOfWorkFactory:
    return get_container(request).uow_factory


def get_health(request: Request) -> HealthPort:
    return get_container(request).health


def get_password_hasher(request: Request) -> PasswordHasherPort:
    return get_container(request).password_hasher


def get_llm_adapter(request: Request) -> LlmAdapterPort:
    return get_container(request).llm


def get_terraform_executor(request: Request) -> TerraformExecutorPort:
    return get_container(request).terraform_executor


def get_token_service(request: Request) -> TokenServicePort:
    return get_container(request).token_service


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    container: ContainerPort = Depends(get_container),
) -> User:
    """The account behind ``Authorization: Bearer <access token>``.

    Raises a domain error, which the error handlers turn into 401 (no or bad
    token) or 403 (the account exists but is disabled).
    """
    if credentials is None:
        raise TokenInvalidError("Authentication is required.")
    use_case = GetCurrentUser(uow_factory=container.uow_factory, tokens=container.token_service)
    return await use_case.execute(access_token=credentials.credentials)


def require_roles(*roles: Role) -> Callable[..., Awaitable[User]]:
    """Dependency factory: 403 unless the caller's account holds one of ``roles``."""

    async def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise ForbiddenError(f"This action requires one of these roles: {', '.join(roles)}.")
        return user

    return dependency
