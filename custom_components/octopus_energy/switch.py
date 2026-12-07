import logging

import voluptuous as vol

from homeassistant.helpers import entity_platform
import homeassistant.helpers.config_validation as cv

from .utils.debug_overrides import async_get_account_debug_override
from .intelligent.smart_charge import OctopusEnergyIntelligentSmartCharge
from .intelligent.bump_charge import OctopusEnergyIntelligentBumpCharge
from .intelligent.charging_duration_capped import OctopusEnergyIntelligentChargingDurationCapped
from .intelligent import get_intelligent_features
from .api_client.intelligent_device import IntelligentDevice
from .coordinators.intelligent_device import IntelligentDeviceCoordinatorResult

from .const import (
  CONFIG_ACCOUNT_ID,
  DATA_CLIENT,
  DATA_INTELLIGENT_DEVICES,
  DOMAIN,

  CONFIG_MAIN_API_KEY,

  DATA_INTELLIGENT_SETTINGS_COORDINATOR,
  DATA_INTELLIGENT_DISPATCHES_COORDINATOR
)

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass, entry, async_add_entities):
  """Setup sensors based on our entry"""
  config = dict(entry.data)

  if CONFIG_MAIN_API_KEY in config:
    await async_setup_intelligent_sensors(hass, config, async_add_entities)

  return True

async def async_setup_intelligent_sensors(hass, config, async_add_entities):
  _LOGGER.debug('Setting up intelligent sensors')
  
  entities = []

  account_id = config[CONFIG_ACCOUNT_ID]

  account_debug_override = await async_get_account_debug_override(hass, account_id)

  client = hass.data[DOMAIN][account_id][DATA_CLIENT]
  intelligent_result: IntelligentDeviceCoordinatorResult = hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DEVICES] if DATA_INTELLIGENT_DEVICES in hass.data[DOMAIN][account_id] else None
  intelligent_devices: list[IntelligentDevice] = intelligent_result.devices if intelligent_result is not None else []

  for intelligent_device in intelligent_devices:
    intelligent_features = get_intelligent_features(intelligent_device.provider)
    settings_coordinator = hass.data[DOMAIN][account_id][DATA_INTELLIGENT_SETTINGS_COORDINATOR.format(intelligent_device.id)]
    dispatches_coordinator = hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES_COORDINATOR.format(intelligent_device.id)]

    if intelligent_features.bump_charge_supported:
      entities.append(OctopusEnergyIntelligentSmartCharge(hass, settings_coordinator, client, intelligent_device, account_id, account_debug_override.mock_intelligent_controls if account_debug_override is not None else False))
      entities.append(OctopusEnergyIntelligentChargingDurationCapped(hass, settings_coordinator, client, intelligent_device, account_id, account_debug_override.mock_intelligent_controls if account_debug_override is not None else False))

    if intelligent_features.smart_charge_supported:
      entities.append(OctopusEnergyIntelligentBumpCharge(hass, dispatches_coordinator, client, intelligent_device, account_id, account_debug_override.mock_intelligent_controls if account_debug_override is not None else False))

  if len(entities) > 0:
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
      "set_charging_duration_capped",
      vol.All(
        cv.make_entity_service_schema(
          {
            vol.Required("is_enabled"): cv.boolean,
          },
          extra=vol.ALLOW_EXTRA,
        ),
      ),
      "async_set_charging_duration_capped"
    )

  async_add_entities(entities)