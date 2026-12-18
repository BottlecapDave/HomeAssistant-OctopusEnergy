from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType

from homeassistant.helpers.entity import generate_entity_id, DeviceInfo

from ..const import (
  DOMAIN,
)


class OctopusEnergyAccountSensor:
  def __init__(self, account_id: str):
    """Init sensor"""
    self._account_id = account_id
    self._attr_device_info = DeviceInfo(
      identifiers={(DOMAIN, account_id)},
      name=f"Account ({account_id})",
      connections=set(),
      entry_type=DeviceEntryType.SERVICE,
    )
