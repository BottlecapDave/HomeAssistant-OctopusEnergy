from .base import OctopusEnergyBaseDataLastRetrieved
from ..octoplus.base import OctopusEnergyOctoplusSensor


class OctopusEnergyPowerDownDataLastRetrieved(OctopusEnergyOctoplusSensor, OctopusEnergyBaseDataLastRetrieved):
  """Sensor for displaying the last time the power down data was last retrieved."""

  def __init__(self, hass, coordinator, account_id):
    """Init sensor."""
    self._account_id = account_id
    OctopusEnergyOctoplusSensor.__init__(self, account_id)
    OctopusEnergyBaseDataLastRetrieved.__init__(self, hass, coordinator)

  @property
  def unique_id(self):
    """The id of the sensor."""
    return f"octopus_energy_{self._account_id}_power_down_data_last_retrieved"

  @property
  def name(self):
    """Name of the sensor."""
    return f"Power Down Data Last Retrieved ({self._account_id})"
