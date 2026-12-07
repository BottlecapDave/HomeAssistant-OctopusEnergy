from datetime import datetime, timedelta, timezone

import mock
import pytest

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from custom_components.octopus_energy.api_client.intelligent_device import IntelligentDevice
from custom_components.octopus_energy.api_client.intelligent_device_settings import IntelligentDeviceSettings
from custom_components.octopus_energy.const import INTELLIGENT_DEVICE_KIND_ELECTRIC_VEHICLE_CHARGERS
from custom_components.octopus_energy.coordinators.intelligent_settings import IntelligentCoordinatorResult
from custom_components.octopus_energy.intelligent.charging_duration_capped import OctopusEnergyIntelligentChargingDurationCapped

now = datetime(2026, 12, 6, 16, 0, 0, tzinfo=timezone.utc)

def create_device():
  return IntelligentDevice(
    id="device-id",
    provider="MYENERGI",
    make="Myenergi",
    model="Zappi smart EV",
    vehicleBatterySizeInKwh=None,
    chargePointPowerInKw=6.5,
    device_type=INTELLIGENT_DEVICE_KIND_ELECTRIC_VEHICLE_CHARGERS,
    capabilities=None
  )

def create_settings_result(capped: str | None, last_evaluated: datetime = now):
  preferences = {
    "targetType": "RELATIVE_STATE_OF_CHARGE",
    "unit": "PERCENTAGE",
    "mode": "CHARGE",
    "schedules": []
  }
  if capped is not None:
    preferences["isChargingDurationCapped"] = capped

  settings = IntelligentDeviceSettings.model_validate({
    "id": "device-id",
    "status": { "isSuspended": False },
    "preferences": preferences
  })
  return IntelligentCoordinatorResult(last_evaluated, 1, settings)

def create_entity(coordinator_data, client = None):
  hass = mock.MagicMock()
  hass.states.async_available.return_value = True
  coordinator = mock.MagicMock()
  coordinator.data = coordinator_data
  entity = OctopusEnergyIntelligentChargingDurationCapped(hass, coordinator, client if client is not None else mock.MagicMock(), create_device(), "A-123", False)
  entity.async_write_ha_state = mock.MagicMock()
  return entity

def handle_coordinator_update(entity):
  with mock.patch.object(CoordinatorEntity, "_handle_coordinator_update", mock.MagicMock()):
    entity._handle_coordinator_update()

@pytest.mark.parametrize("capped,expected_is_on,expected_available", [
  ("ENABLED", True, True),
  ("DISABLED", False, True),
  ("NOT_APPLICABLE", False, False),
])
def test_when_settings_retrieved_then_state_reflects_charging_duration_cap(capped: str, expected_is_on: bool, expected_available: bool):
  # Arrange
  entity = create_entity(create_settings_result(capped))

  # Act
  handle_coordinator_update(entity)

  # Assert
  assert entity.is_on is expected_is_on
  assert entity.available is expected_available

def test_when_charging_duration_cap_not_in_settings_then_state_is_kept():
  # Arrange
  entity = create_entity(create_settings_result("ENABLED"))
  handle_coordinator_update(entity)
  entity.coordinator.data = create_settings_result(None)

  # Act
  handle_coordinator_update(entity)

  # Assert
  assert entity.is_on is True
  assert entity.available is True

def test_when_cap_becomes_applicable_again_then_entity_is_available():
  # Arrange
  entity = create_entity(create_settings_result("NOT_APPLICABLE"))
  handle_coordinator_update(entity)
  entity.coordinator.data = create_settings_result("ENABLED")

  # Act
  handle_coordinator_update(entity)

  # Assert
  assert entity.is_on is True
  assert entity.available is True

@pytest.mark.asyncio
@pytest.mark.parametrize("turn_on", [True, False])
async def test_when_switched_then_cap_is_sent_and_older_settings_are_ignored(turn_on: bool):
  # Arrange
  client = mock.MagicMock()
  client.async_set_intelligent_charging_duration_capped = mock.AsyncMock()
  # Settings retrieved before the switch was used hold the opposite value
  entity = create_entity(create_settings_result("DISABLED" if turn_on else "ENABLED", now - timedelta(minutes=1)), client)
  handle_coordinator_update(entity)

  # Act
  with mock.patch("custom_components.octopus_energy.intelligent.charging_duration_capped.utcnow", return_value=now):
    if turn_on:
      await entity.async_turn_on()
    else:
      await entity.async_turn_off()
  handle_coordinator_update(entity)

  # Assert
  client.async_set_intelligent_charging_duration_capped.assert_awaited_once_with("device-id", turn_on)
  assert entity.is_on is turn_on

  # Settings retrieved afterwards win again
  entity.coordinator.data = create_settings_result("DISABLED" if turn_on else "ENABLED", now + timedelta(minutes=1))
  handle_coordinator_update(entity)
  assert entity.is_on is (not turn_on)

@pytest.mark.asyncio
async def test_when_cap_can_not_be_set_then_state_is_unchanged():
  # Arrange
  client = mock.MagicMock()
  client.async_set_intelligent_charging_duration_capped = mock.AsyncMock(side_effect=Exception("KT-CT-4389"))
  entity = create_entity(create_settings_result("DISABLED"), client)
  handle_coordinator_update(entity)

  # Act
  with pytest.raises(Exception):
    await entity.async_turn_on()

  # Assert
  assert entity.is_on is False
