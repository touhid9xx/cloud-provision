"""The authentication use cases over in-memory fakes.

No database, no cryptography, no HTTP: the fakes make every side effect
visible, so these tests can assert the rules that matter - one Unit of Work
and one commit per write, nothing written when a rule refuses the request,
and identical answers for every kind of credential failure.
"""

from __future__ import annotations

from datetime import timedelta
from typing import cast
from uuid import uuid4

import pytest

from backend.application.ports import UnitOfWorkFactory
from backend.application.use_cases.auth import (
    ActivateUser,
    DisableUser,
    GetCurrentUser,
    ListUsers,
    LoginUser,
    LogoutUser,
    RefreshTokens,
    RegisterUser,
    SetUserRole,
    TokenPair,
)
from backend.domain.exceptions import (
    EmailTakenError,
    InactiveUserError,
    InvalidCredentialsError,
    ResourceNotFoundError,
    TokenInvalidError,
    TokenRevokedError,
    ValidationError,
)
from backend.domain.user import User
from backend.infrastructure.security.auth_service import JwtTokenService
from backend.tests.fakes import FakePasswordHasher, FakeUnitOfWorkFactory

EMAIL = "user@example.com"
OTHER_EMAIL = "other@example.com"
PASSWORD = "Correct-Horse-9!"
WRONG_PASSWORD = "Not-The-Password-1!"

#: Same secret for every test, so a token issued in one place decodes in another.
TOKENS = JwtTokenService(
    secret="unit-test-secret-that-is-long-enough-0123",
    access_ttl=timedelta(minutes=15),
    refresh_ttl=timedelta(days=7),
)


def make_register(uow: FakeUnitOfWorkFactory) -> RegisterUser:
    return RegisterUser(uow_factory=_factory(uow), hasher=FakePasswordHasher())


def make_login(uow: FakeUnitOfWorkFactory) -> LoginUser:
    return LoginUser(uow_factory=_factory(uow), hasher=FakePasswordHasher(), tokens=TOKENS)


def make_refresh(uow: FakeUnitOfWorkFactory) -> RefreshTokens:
    return RefreshTokens(uow_factory=_factory(uow), tokens=TOKENS)


async def register(uow: FakeUnitOfWorkFactory, email: str = EMAIL) -> User:
    return await make_register(uow).execute(email=email, password=PASSWORD)


async def login(uow: FakeUnitOfWorkFactory, email: str = EMAIL) -> TokenPair:
    return await make_login(uow).execute(email=email, password=PASSWORD)


async def disable(uow: FakeUnitOfWorkFactory, email: str = EMAIL) -> None:
    """Turn an account off through the repository, as an admin action would."""
    user = await uow.units[-1].users.by_email(email)
    assert user is not None
    await uow.units[-1].users.update(user.disable())


@pytest.fixture
def uow() -> FakeUnitOfWorkFactory:
    return FakeUnitOfWorkFactory()


def _factory(uow: FakeUnitOfWorkFactory) -> UnitOfWorkFactory:
    """The fake factory as the use cases see it.

    The fakes back every repository loosely, so mypy cannot prove the whole
    UnitOfWork protocol. The auth use cases only touch ``users``, ``commit``
    and ``rollback``, which the fake implements exactly - this cast asserts
    nothing more than that.
    """
    return cast(UnitOfWorkFactory, uow)


# --------------------------------------------------------------------------------------
# Register
# --------------------------------------------------------------------------------------
async def test_the_first_account_becomes_the_admin(uow: FakeUnitOfWorkFactory) -> None:
    user = await register(uow)

    assert user.role == "admin"
    assert user.is_active


async def test_every_later_account_is_a_viewer(uow: FakeUnitOfWorkFactory) -> None:
    await register(uow)
    user = await register(uow, OTHER_EMAIL)

    assert user.role == "viewer"


async def test_a_duplicate_address_is_refused_without_a_write(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await register(uow)
    commits_before = uow.commit_count

    with pytest.raises(EmailTakenError):
        await register(uow, "USER@example.com")  # the same address, differently cased

    assert uow.commit_count == commits_before


async def test_a_weak_password_is_refused_before_a_unit_of_work_is_opened(
    uow: FakeUnitOfWorkFactory,
) -> None:
    with pytest.raises(ValidationError):
        await make_register(uow).execute(email=EMAIL, password="too-short")

    assert uow.units == []


async def test_a_malformed_address_is_refused_before_a_unit_of_work_is_opened(
    uow: FakeUnitOfWorkFactory,
) -> None:
    with pytest.raises(ValidationError):
        await make_register(uow).execute(email="not-an-email", password=PASSWORD)

    assert uow.units == []


async def test_a_register_opens_one_unit_and_commits_once(uow: FakeUnitOfWorkFactory) -> None:
    await register(uow)

    assert len(uow.units) == 1
    assert uow.commit_count == 1
    assert uow.rollback_count == 0


# --------------------------------------------------------------------------------------
# Login
# --------------------------------------------------------------------------------------
async def test_login_issues_a_pair_and_stores_one_refresh_token(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await register(uow)

    pair = await login(uow)

    assert pair.token_type == "bearer"
    assert pair.expires_in == 900  # the default fifteen minutes
    assert pair.access_token != pair.refresh_token
    assert uow.units[-1].commit_count == 1
    assert uow.units[-1].users.items[0].refresh_jti is not None


async def test_a_wrong_password_and_an_unknown_address_answer_identically(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await register(uow)
    commits_before = uow.commit_count

    with pytest.raises(InvalidCredentialsError) as wrong_password:
        await make_login(uow).execute(email=EMAIL, password=WRONG_PASSWORD)
    with pytest.raises(InvalidCredentialsError) as unknown_address:
        await make_login(uow).execute(email="nobody@example.com", password=PASSWORD)

    assert str(wrong_password.value) == str(unknown_address.value)
    assert uow.commit_count == commits_before  # neither attempt wrote anything


async def test_a_disabled_account_cannot_log_in(uow: FakeUnitOfWorkFactory) -> None:
    await register(uow)
    await disable(uow)

    with pytest.raises(InactiveUserError):
        await make_login(uow).execute(email=EMAIL, password=PASSWORD)


async def test_a_login_opens_one_unit_and_commits_once(uow: FakeUnitOfWorkFactory) -> None:
    await register(uow)
    units_before = len(uow.units)

    await login(uow)

    assert len(uow.units) == units_before + 1
    assert uow.units[-1].commit_count == 1


# --------------------------------------------------------------------------------------
# Refresh
# --------------------------------------------------------------------------------------
async def test_refresh_rotates_the_pair_and_rejects_the_old_token(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await register(uow)
    first = await login(uow)

    second = await make_refresh(uow).execute(refresh_token=first.refresh_token)

    assert second.access_token != first.access_token
    assert second.refresh_token != first.refresh_token
    with pytest.raises(TokenRevokedError):
        await make_refresh(uow).execute(refresh_token=first.refresh_token)


async def test_refresh_refuses_an_access_token(uow: FakeUnitOfWorkFactory) -> None:
    await register(uow)
    pair = await login(uow)

    with pytest.raises(TokenInvalidError):
        await make_refresh(uow).execute(refresh_token=pair.access_token)


async def test_a_disabled_account_cannot_refresh(uow: FakeUnitOfWorkFactory) -> None:
    await register(uow)
    pair = await login(uow)
    await disable(uow)

    with pytest.raises(InactiveUserError):
        await make_refresh(uow).execute(refresh_token=pair.refresh_token)


# --------------------------------------------------------------------------------------
# Logout
# --------------------------------------------------------------------------------------
async def test_logout_revokes_the_refresh_token(uow: FakeUnitOfWorkFactory) -> None:
    user = await register(uow)
    pair = await login(uow)

    await LogoutUser(uow_factory=_factory(uow), tokens=TOKENS).execute(
        user=user, refresh_token=pair.refresh_token
    )

    with pytest.raises(TokenRevokedError):
        await make_refresh(uow).execute(refresh_token=pair.refresh_token)


async def test_logout_without_a_refresh_token_writes_nothing(
    uow: FakeUnitOfWorkFactory,
) -> None:
    user = await register(uow)
    await login(uow)
    commits_before = uow.commit_count

    await LogoutUser(uow_factory=_factory(uow), tokens=TOKENS).execute(
        user=user, refresh_token=None
    )

    assert uow.commit_count == commits_before


async def test_logout_leaves_someone_elses_token_alone(uow: FakeUnitOfWorkFactory) -> None:
    mine = await register(uow)
    await register(uow, OTHER_EMAIL)
    my_pair = await login(uow)
    their_pair = await login(uow, OTHER_EMAIL)

    await LogoutUser(uow_factory=_factory(uow), tokens=TOKENS).execute(
        user=mine, refresh_token=their_pair.refresh_token
    )

    # Their token still rotates, and mine still works too.
    await make_refresh(uow).execute(refresh_token=their_pair.refresh_token)
    await make_refresh(uow).execute(refresh_token=my_pair.refresh_token)


# --------------------------------------------------------------------------------------
# Who am I, and the admin's list
# --------------------------------------------------------------------------------------
async def test_me_returns_the_account_behind_an_access_token(
    uow: FakeUnitOfWorkFactory,
) -> None:
    user = await register(uow)
    pair = await login(uow)

    found = await GetCurrentUser(uow_factory=_factory(uow), tokens=TOKENS).execute(
        access_token=pair.access_token
    )

    assert found.id == user.id
    assert found.email == EMAIL


async def test_me_refuses_a_refresh_token(uow: FakeUnitOfWorkFactory) -> None:
    await register(uow)
    pair = await login(uow)

    with pytest.raises(TokenInvalidError):
        await GetCurrentUser(uow_factory=_factory(uow), tokens=TOKENS).execute(
            access_token=pair.refresh_token
        )


async def test_me_refuses_an_account_that_was_disabled_after_signing(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await register(uow)
    pair = await login(uow)
    await disable(uow)

    with pytest.raises(InactiveUserError):
        await GetCurrentUser(uow_factory=_factory(uow), tokens=TOKENS).execute(
            access_token=pair.access_token
        )


async def test_list_users_returns_the_accounts_oldest_first(
    uow: FakeUnitOfWorkFactory,
) -> None:
    await register(uow, "first@example.com")
    await register(uow, "second@example.com")

    users = await ListUsers(uow_factory=_factory(uow)).execute()

    assert [account.email for account in users] == ["first@example.com", "second@example.com"]


# --------------------------------------------------------------------------------------
# Account administration (F9)
# --------------------------------------------------------------------------------------
async def test_admin_can_change_a_role_with_audit(uow: FakeUnitOfWorkFactory) -> None:
    admin = await register(uow)
    viewer = await register(uow, OTHER_EMAIL)

    updated = await SetUserRole(uow_factory=_factory(uow)).execute(
        actor_id=admin.id, user_id=viewer.id, role="operator"
    )

    assert updated.role == "operator"
    assert uow.repos.audit.items[-1].action == "user.role_changed"


async def test_an_admin_cannot_change_their_own_role(uow: FakeUnitOfWorkFactory) -> None:
    admin = await register(uow)

    with pytest.raises(ValidationError):
        await SetUserRole(uow_factory=_factory(uow)).execute(
            actor_id=admin.id, user_id=admin.id, role="viewer"
        )


async def test_disable_blocks_login_and_activate_restores_it(
    uow: FakeUnitOfWorkFactory,
) -> None:
    admin = await register(uow)
    viewer = await register(uow, OTHER_EMAIL)
    await DisableUser(uow_factory=_factory(uow)).execute(actor_id=admin.id, user_id=viewer.id)

    with pytest.raises(InactiveUserError):
        await make_login(uow).execute(email=OTHER_EMAIL, password=PASSWORD)

    await ActivateUser(uow_factory=_factory(uow)).execute(actor_id=admin.id, user_id=viewer.id)
    pair = await make_login(uow).execute(email=OTHER_EMAIL, password=PASSWORD)
    assert pair.access_token


async def test_an_admin_cannot_disable_themselves(uow: FakeUnitOfWorkFactory) -> None:
    admin = await register(uow)

    with pytest.raises(ValidationError):
        await DisableUser(uow_factory=_factory(uow)).execute(actor_id=admin.id, user_id=admin.id)


async def test_administering_a_missing_account_is_not_found(
    uow: FakeUnitOfWorkFactory,
) -> None:
    admin = await register(uow)

    with pytest.raises(ResourceNotFoundError):
        await DisableUser(uow_factory=_factory(uow)).execute(actor_id=admin.id, user_id=uuid4())
