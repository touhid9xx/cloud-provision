"""Authentication use cases.

Register, login, refresh, logout, "who am I" and the admin's account list.
Every write opens exactly one Unit of Work and commits exactly once; reads
never commit. Tokens are issued after the commit, so a client only ever
receives a token for state that is already durable.

The rules that decide *what* is allowed (email shape, password policy,
refresh-token lifetime) live in :mod:`backend.domain`; this module only
sequences them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from backend.application.ports import (
    PasswordHasherPort,
    TokenServicePort,
    UnitOfWorkFactory,
)
from backend.domain.audit import AuditEntry
from backend.domain.exceptions import (
    EmailTakenError,
    InactiveUserError,
    InvalidCredentialsError,
    ResourceNotFoundError,
    TokenError,
    TokenInvalidError,
    TokenRevokedError,
    ValidationError,
)
from backend.domain.passwords import validate_password_policy
from backend.domain.user import Role, User, normalize_email

#: The message every credential failure shares, so responses never reveal
#: whether an address has an account.
CREDENTIALS_MESSAGE = "Email or password is incorrect."


def _normalized_for_login(email: str) -> str:
    """Normalise an address, or report it as a credential failure."""
    try:
        return normalize_email(email)
    except ValidationError as exc:
        raise InvalidCredentialsError(CREDENTIALS_MESSAGE) from exc


@dataclass(frozen=True)
class TokenPair:
    """The two tokens a client receives from login and refresh."""

    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "bearer"


@dataclass(slots=True)
class RegisterUser:
    """Create an account.

    The first account of an uninitialised installation becomes the admin -
    the portal has no other way to mint its first privileged user - and every
    account after it is a viewer. Raising a role is a separate, admin-only
    action.
    """

    uow_factory: UnitOfWorkFactory
    hasher: PasswordHasherPort

    async def execute(self, *, email: str, password: str) -> User:
        normalized = normalize_email(email)
        validate_password_policy(password)
        async with self.uow_factory() as uow:
            if await uow.users.by_email(normalized) is not None:
                raise EmailTakenError("An account with this email already exists.")
            role: Role = "admin" if await uow.users.count() == 0 else "viewer"
            user = User.create(
                email=normalized,
                password_hash=self.hasher.hash(password),
                role=role,
            )
            await uow.users.add(user)
            await uow.commit()
        return user


@dataclass(slots=True)
class LoginUser:
    """Exchange an email and password for a token pair."""

    uow_factory: UnitOfWorkFactory
    hasher: PasswordHasherPort
    tokens: TokenServicePort

    async def execute(self, *, email: str, password: str) -> TokenPair:
        normalized = _normalized_for_login(email)
        async with self.uow_factory() as uow:
            user = await uow.users.by_email(normalized)
            if user is None:
                # Still run a verification: an unknown address must cost the
                # same time as a wrong password, or response times would
                # disclose which addresses have accounts.
                self.hasher.verify(password, self.hasher.dummy_hash())
                raise InvalidCredentialsError(CREDENTIALS_MESSAGE)
            if not self.hasher.verify(password, user.password_hash):
                raise InvalidCredentialsError(CREDENTIALS_MESSAGE)
            if not user.is_active:
                raise InactiveUserError("This account has been disabled.")
            jti = uuid4()
            user = user.with_refresh_token(jti, datetime.now(UTC) + self.tokens.refresh_ttl)
            await uow.users.update(user)
            await uow.commit()
        return _pair(self.tokens, user, jti)


@dataclass(slots=True)
class RefreshTokens:
    """Rotate a refresh token into a fresh pair.

    A refresh token is single use: the stored id is replaced, so replaying the
    old token fails with :class:`TokenRevokedError`.
    """

    uow_factory: UnitOfWorkFactory
    tokens: TokenServicePort

    async def execute(self, *, refresh_token: str) -> TokenPair:
        claims = self.tokens.decode(refresh_token)
        if claims.kind != "refresh" or claims.jti is None:
            raise TokenInvalidError("A refresh token was expected.")
        async with self.uow_factory() as uow:
            user = await uow.users.by_id(claims.user_id)
            if user is None:
                raise TokenInvalidError("This token is not valid.")
            if not user.is_active:
                raise InactiveUserError("This account has been disabled.")
            if not user.is_refresh_token_current(claims.jti):
                raise TokenRevokedError("This refresh token is no longer valid.")
            jti = uuid4()
            user = user.with_refresh_token(jti, datetime.now(UTC) + self.tokens.refresh_ttl)
            await uow.users.update(user)
            await uow.commit()
        return _pair(self.tokens, user, jti)


@dataclass(slots=True)
class LogoutUser:
    """Revoke the refresh token the client presents.

    Logging out is best effort: an unreadable or foreign token simply has
    nothing to revoke, and the caller still succeeds.
    """

    uow_factory: UnitOfWorkFactory
    tokens: TokenServicePort

    async def execute(self, *, user: User, refresh_token: str | None) -> None:
        if refresh_token is None:
            return
        try:
            claims = self.tokens.decode(refresh_token)
        except TokenError:
            return
        if claims.kind != "refresh" or claims.jti is None or claims.user_id != user.id:
            return
        async with self.uow_factory() as uow:
            stored = await uow.users.by_id(user.id)
            if stored is None or not stored.is_refresh_token_current(claims.jti):
                return
            await uow.users.update(stored.revoke_refresh_token())
            await uow.commit()


@dataclass(slots=True)
class GetCurrentUser:
    """Resolve a bearer access token to the account it stands for.

    The account is read from the database rather than trusted from the token,
    so a revoked or disabled account is refused even while its access token is
    still inside its lifetime.
    """

    uow_factory: UnitOfWorkFactory
    tokens: TokenServicePort

    async def execute(self, *, access_token: str) -> User:
        claims = self.tokens.decode(access_token)
        if claims.kind != "access":
            raise TokenInvalidError("An access token was expected.")
        async with self.uow_factory() as uow:
            user = await uow.users.by_id(claims.user_id)
            if user is None:
                raise TokenInvalidError("This token is not valid.")
            if not user.is_active:
                raise InactiveUserError("This account has been disabled.")
        return user


@dataclass(slots=True)
class ListUsers:
    """Every account, oldest first. The route guards it with the admin role."""

    uow_factory: UnitOfWorkFactory

    async def execute(self) -> list[User]:
        async with self.uow_factory() as uow:
            users = await uow.users.all()
        return sorted(users, key=lambda account: account.created_at)


@dataclass(slots=True)
class SetUserRole:
    """Change an account's role (admin-guarded at the route, audited here).

    An admin cannot change their own role - demoting yourself is how portals
    lock everyone out. Re-setting the current role is an idempotent no-op.
    """

    uow_factory: UnitOfWorkFactory

    async def execute(self, *, actor_id: UUID, user_id: UUID, role: Role) -> User:
        if actor_id == user_id:
            raise ValidationError("You cannot change your own role.")
        async with self.uow_factory() as uow:
            target = await uow.users.by_id(user_id)
            if target is None:
                raise ResourceNotFoundError(f"Account {user_id} does not exist.")
            if target.role == role:
                return target
            updated = target.with_role(role)
            await uow.users.update(updated)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action="user.role_changed",
                    subject_type="user",
                    subject_id=user_id,
                    details={"from_role": target.role, "to_role": role},
                )
            )
            await uow.commit()
        return updated


@dataclass(slots=True)
class DisableUser:
    """Disable an account (its refresh token dies with it, per the domain)."""

    uow_factory: UnitOfWorkFactory

    async def execute(self, *, actor_id: UUID, user_id: UUID) -> User:
        if actor_id == user_id:
            raise ValidationError("You cannot disable your own account.")
        async with self.uow_factory() as uow:
            target = await uow.users.by_id(user_id)
            if target is None:
                raise ResourceNotFoundError(f"Account {user_id} does not exist.")
            if not target.is_active:
                return target
            updated = target.disable()
            await uow.users.update(updated)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action="user.disabled",
                    subject_type="user",
                    subject_id=user_id,
                )
            )
            await uow.commit()
        return updated


@dataclass(slots=True)
class ActivateUser:
    """Re-enable a disabled account (it must sign in again for new tokens)."""

    uow_factory: UnitOfWorkFactory

    async def execute(self, *, actor_id: UUID, user_id: UUID) -> User:
        async with self.uow_factory() as uow:
            target = await uow.users.by_id(user_id)
            if target is None:
                raise ResourceNotFoundError(f"Account {user_id} does not exist.")
            if target.is_active:
                return target
            updated = target.activate()
            await uow.users.update(updated)
            await uow.audit.add(
                AuditEntry.create(
                    actor_id=actor_id,
                    action="user.activated",
                    subject_type="user",
                    subject_id=user_id,
                )
            )
            await uow.commit()
        return updated


def _pair(tokens: TokenServicePort, user: User, jti: UUID) -> TokenPair:
    """Build the response tokens for an account whose refresh token was just stored."""
    return TokenPair(
        access_token=tokens.issue_access(user.id, user.role),
        refresh_token=tokens.issue_refresh(user.id, jti),
        expires_in=int(tokens.access_ttl.total_seconds()),
    )
