import logging

from homeassistant.const import (
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import generate_entity_id

from homeassistant.helpers.update_coordinator import (
  CoordinatorEntity
)
from homeassistant.components.switch import SwitchEntity
from homeassistant.util.dt import (utcnow)
from homeassistant.helpers.restore_state import RestoreEntity

from .base import OctopusEnergyIntelligentSensor
from ..api_client import OctopusEnergyApiClient
from ..coordinators.intelligent_settings import IntelligentCoordinatorResult
from ..utils.attributes import dict_to_typed_dict

_LOGGER = logging.getLogger(__name__)

CHARGING_DURATION_CAPPED_ENABLED = "ENABLED"
CHARGING_DURATION_CAPPED_DISABLED = "DISABLED"
CHARGING_DURATION_CAPPED_NOT_APPLICABLE = "NOT_APPLICABLE"

class OctopusEnergyIntelligentChargingDurationCapped(CoordinatorEntity, SwitchEntity, OctopusEnergyIntelligentSensor, RestoreEntity):
  """Switch for seeing and setting the charging duration cap."""

  def __init__(self, hass: HomeAssistant, coordinator, client: OctopusEnergyApiClient, device, account_id: str, is_mocked: bool):
    """Init sensor."""
    # Pass coordinator to base class
    CoordinatorEntity.__init__(self, coordinator)
    OctopusEnergyIntelligentSensor.__init__(self, device)

    self._state = False
    self._is_applicable = True
    self._last_updated = None
    self._client = client
    self._account_id = account_id
    self._attributes = {}
    self._is_mocked = is_mocked
    self.entity_id = generate_entity_id("switch.{}", self.unique_id, hass=hass)

  @property
  def unique_id(self):
    """The id of the sensor."""
    return f"octopus_energy_{self._device.id}_intelligent_charging_duration_capped"
    
  @property
  def name(self):
    """Name of the sensor."""
    return f"Intelligent Charging Duration Capped ({self._device.id})"

  @property
  def icon(self):
    """Icon of the sensor."""
    return "mdi:timer-lock-outline"

  @property
  def available(self) -> bool:
    """The cap is not offered for every device or tariff."""
    return self._is_applicable

  @property
  def extra_state_attributes(self):
    """Attributes of the sensor."""
    return self._attributes

  @property
  def is_on(self):
    return self._state
  
  @callback
  def _handle_coordinator_update(self) -> None:
    """Determines if the charging duration cap is currently on."""
    settings_result: IntelligentCoordinatorResult = self.coordinator.data if self.coordinator is not None and self.coordinator.data is not None else None
    if settings_result is None or (self._last_updated is not None and self._last_updated > settings_result.last_retrieved):
      return self._state

    if settings_result.settings is not None:
      capped = settings_result.settings.preferences.isChargingDurationCapped
      if capped == CHARGING_DURATION_CAPPED_NOT_APPLICABLE:
        self._is_applicable = False
      elif capped in (CHARGING_DURATION_CAPPED_ENABLED, CHARGING_DURATION_CAPPED_DISABLED):
        self._is_applicable = True
        self._state = capped == CHARGING_DURATION_CAPPED_ENABLED
    
    self._attributes = dict_to_typed_dict(self._attributes)
    super()._handle_coordinator_update()

  async def async_turn_on(self):
    """Turn on the switch."""
    await self.async_set_charging_duration_capped(True)

  async def async_turn_off(self):
    """Turn off the switch."""
    await self.async_set_charging_duration_capped(False)

  async def async_set_charging_duration_capped(self, is_enabled: bool):
    """Enable or disable the charging duration cap."""
    try:
      await self._client.async_set_intelligent_charging_duration_capped(
        self._device.id,
        is_enabled
      )
    except Exception as e:
      if self._is_mocked:
        _LOGGER.warning(f'Suppress async_set_charging_duration_capped error due to mocking mode: {e}')
      else:
        raise

    self._state = is_enabled
    self._last_updated = utcnow()
    self.async_write_ha_state()

  async def async_added_to_hass(self):
    """Call when entity about to be added to hass."""
    # If not None, we got an initial value.
    await super().async_added_to_hass()
    state = await self.async_get_last_state()

    if state is not None:
      self._state = None if state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else state.state == STATE_ON
      self._attributes = dict_to_typed_dict(state.attributes)
    
    if (self._state is None):
      self._state = False
    
    _LOGGER.debug(f'Restored OctopusEnergyIntelligentChargingDurationCapped state: {self._state}')
