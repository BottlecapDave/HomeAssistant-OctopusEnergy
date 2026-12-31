import json
from datetime import datetime, timedelta, timezone
from unittest import mock

import pytest
from homeassistant.helpers.json import json_bytes

from custom_components.octopus_energy.api_client import OctopusEnergyApiClient
from custom_components.octopus_energy.api_client.free_electricity_sessions import (
  FreeElectricitySession,
  FreeElectricitySessionsResponse,
)
from custom_components.octopus_energy.api_client.saving_sessions import SavingSession, SavingSessionsResponse
from custom_components.octopus_energy.const import (
  DATA_CLIENT,
  DOMAIN,
  EVENT_NEW_FREE_ELECTRICITY_SESSION,
  EVENT_NEW_POWER_DOWN_SESSION,
  EVENT_NEW_POWER_UP_SESSION,
)
from custom_components.octopus_energy.coordinators import power_up_down_sessions

ACCOUNT_ID = "A-123"
CURRENT = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
MODULE = "custom_components.octopus_energy.coordinators.power_up_down_sessions"


class FakeStore:
  """In memory replacement for the Home Assistant store, which serialises in the same way"""

  files: dict[str, bytes] = {}

  def __init__(self, hass, version, key):
    self._key = key

  async def async_load(self):
    return json.loads(self.files[self._key]) if self._key in self.files else None

  async def async_save(self, data):
    self.files[self._key] = json_bytes(data)


@pytest.fixture(autouse=True)
def store():
  FakeStore.files = {}
  with mock.patch("homeassistant.helpers.storage.Store", FakeStore):
    yield FakeStore


def create_free_electricity_session(id: str, start: datetime):
  return FreeElectricitySession(id, f"FREE_{id}", start, start + timedelta(hours=1))


def create_saving_session(id: str, start: datetime):
  return SavingSession(id, f"SAVING_{id}", start, start + timedelta(hours=1), 100)


async def async_start_and_refresh(
  current: datetime,
  free_electricity_sessions: list[FreeElectricitySession],
  joined_power_up_events: list[SavingSession],
  available_power_down_events: list[SavingSession],
):
  """Simulate Home Assistant starting and performing the first refresh, returning the new session events fired"""
  fired_events: list[tuple[str, str]] = []

  def async_fire(name, metadata):
    if name in (EVENT_NEW_POWER_UP_SESSION, EVENT_NEW_FREE_ELECTRICITY_SESSION, EVENT_NEW_POWER_DOWN_SESSION):
      fired_events.append((name, metadata["event_id"]))

  hass = mock.MagicMock()
  hass.data = {DOMAIN: {ACCOUNT_ID: {DATA_CLIENT: OctopusEnergyApiClient("NOT_REAL")}}}
  hass.bus.async_fire = async_fire

  async def async_mocked_get_saving_sessions(*args, **kwargs):
    return SavingSessionsResponse(available_power_down_events, [], [], joined_power_up_events, "1")

  async def async_mocked_get_free_electricity_sessions(*args, **kwargs):
    return FreeElectricitySessionsResponse(free_electricity_sessions)

  with (
    mock.patch(f"{MODULE}.now", return_value=current),
    mock.patch(f"{MODULE}.DataUpdateCoordinator") as coordinator,
    mock.patch.multiple(
      OctopusEnergyApiClient,
      async_get_saving_sessions=async_mocked_get_saving_sessions,
      async_get_free_electricity_sessions=async_mocked_get_free_electricity_sessions,
    ),
  ):
    await power_up_down_sessions.async_setup_power_up_down_coordinators(hass, ACCOUNT_ID)
    await coordinator.call_args.kwargs["update_method"]()

  return fired_events


@pytest.mark.asyncio
async def test_when_no_cache_present_then_new_power_up_event_only_fired_for_sessions_not_ended():
  # Arrange
  sessions = [
    create_free_electricity_session("past", CURRENT - timedelta(days=365)),
    create_free_electricity_session("ended", CURRENT - timedelta(hours=1)),
    create_free_electricity_session("active", CURRENT - timedelta(minutes=30)),
    create_free_electricity_session("future", CURRENT + timedelta(days=1)),
  ]

  # Act
  fired_events = await async_start_and_refresh(CURRENT, sessions, [], [])

  # Assert
  assert fired_events == [
    (EVENT_NEW_FREE_ELECTRICITY_SESSION, "active"),
    (EVENT_NEW_POWER_UP_SESSION, "active"),
    (EVENT_NEW_FREE_ELECTRICITY_SESSION, "future"),
    (EVENT_NEW_POWER_UP_SESSION, "future"),
  ]


@pytest.mark.asyncio
async def test_when_restarted_then_new_events_only_fired_for_sessions_not_previously_seen():
  # Arrange
  free = [
    create_free_electricity_session("past", CURRENT - timedelta(days=365)),
    create_free_electricity_session("free", CURRENT + timedelta(days=1)),
  ]
  joined = [create_saving_session("joined", CURRENT + timedelta(days=2))]
  power_down = [create_saving_session("down", CURRENT + timedelta(days=3))]

  first_events = await async_start_and_refresh(CURRENT, free, joined, power_down)
  assert {id for (_, id) in first_events} == {"free", "joined", "down"}

  # Act
  restart_events = await async_start_and_refresh(CURRENT + timedelta(minutes=5), free, joined, power_down)

  # A session is announced while Home Assistant is down
  free.append(create_free_electricity_session("new", CURRENT + timedelta(days=4)))
  second_restart_events = await async_start_and_refresh(CURRENT + timedelta(hours=2), free, joined, power_down)

  # Assert
  assert restart_events == []
  assert second_restart_events == [
    (EVENT_NEW_FREE_ELECTRICITY_SESSION, "new"),
    (EVENT_NEW_POWER_UP_SESSION, "new"),
  ]


@pytest.mark.asyncio
async def test_when_cache_was_saved_without_joined_power_up_events_then_cache_still_used(store):
  # Arrange
  free = [create_free_electricity_session("past", CURRENT - timedelta(days=365))]
  power_down = [create_saving_session("down", CURRENT + timedelta(days=3))]
  await async_start_and_refresh(CURRENT, free, [], power_down)

  for key, value in store.files.items():
    data = json.loads(value)
    del data["joined_power_up_events"]
    store.files[key] = json_bytes(data)

  # Act
  fired_events = await async_start_and_refresh(CURRENT + timedelta(minutes=5), free, [], power_down)

  # Assert
  assert fired_events == []
