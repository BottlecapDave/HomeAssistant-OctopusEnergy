import pytest

from homeassistant.core import Context
from homeassistant.exceptions import Unauthorized, UnknownUser

from custom_components.octopus_energy.utils.permissions import async_ensure_admin_user


class MockUser:
  def __init__(self, is_admin: bool):
    self.is_admin = is_admin


class MockAuth:
  def __init__(self, users: dict):
    self._users = users

  async def async_get_user(self, user_id: str):
    return self._users.get(user_id)


class MockHass:
  def __init__(self, users: dict):
    self.auth = MockAuth(users)


@pytest.mark.asyncio
async def test_when_context_is_none_then_no_error_raised():
  await async_ensure_admin_user(MockHass({}), None)  # ty: ignore[invalid-argument-type]


@pytest.mark.asyncio
async def test_when_context_has_no_user_then_no_error_raised():
  await async_ensure_admin_user(MockHass({}), Context())  # ty: ignore[invalid-argument-type]


@pytest.mark.asyncio
async def test_when_user_is_admin_then_no_error_raised():
  await async_ensure_admin_user(MockHass({"admin": MockUser(True)}), Context(user_id="admin"))  # ty: ignore[invalid-argument-type]


@pytest.mark.asyncio
async def test_when_user_is_not_admin_then_unauthorized_raised():
  with pytest.raises(Unauthorized):
    await async_ensure_admin_user(MockHass({"user": MockUser(False)}), Context(user_id="user"))  # ty: ignore[invalid-argument-type]


@pytest.mark.asyncio
async def test_when_user_is_unknown_then_unknown_user_raised():
  with pytest.raises(UnknownUser):
    await async_ensure_admin_user(MockHass({}), Context(user_id="missing"))  # ty: ignore[invalid-argument-type]
