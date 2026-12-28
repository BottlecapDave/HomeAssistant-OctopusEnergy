from homeassistant.helpers.entity import DeviceInfo

from ..const import (
  DOMAIN,
)
from ..api_client.intelligent_device import IntelligentDevice
from ..intelligent import device_type_to_friendly_string

class OctopusEnergyIntelligentSensor:
  
  _unrecorded_attributes = frozenset({"data_last_retrieved"})
  
  def __init__(self, device: IntelligentDevice):
    """Init sensor"""

    self._device = device
    device_type_name = device_type_to_friendly_string(self._device.device_type)
    device_name = f"{self._device.make} {self._device.model}".strip() if (self._device.make is not None and self._device.model is not None) else None
    self._attr_device_info = DeviceInfo(
      identifiers={
        (DOMAIN, self._device.id)
      },
      name=f"{device_name} ({device_type_name})" if device_name is not None else device_type_name,
      connections=set(),
      manufacturer=self._device.make,
      model=self._device.model
    )