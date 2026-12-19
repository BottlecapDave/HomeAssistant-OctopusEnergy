import logging

from homeassistant.const import (
  STATE_UNAVAILABLE,
  STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant, callback

from homeassistant.helpers.update_coordinator import (
  CoordinatorEntity,
  DataUpdateCoordinator,
)

from homeassistant.components.sensor import (
  RestoreSensor,
  SensorDeviceClass,
  SensorStateClass,
)
from homeassistant.const import UnitOfEnergy

from homeassistant.util.dt import now

from ..coordinators.current_consumption import CurrentConsumptionCoordinatorResult
from .base import OctopusEnergyElectricitySensor
from ..utils.attributes import dict_to_typed_dict

_LOGGER = logging.getLogger(__name__)


class OctopusEnergyCurrentTotalElectricityConsumption(
  CoordinatorEntity[DataUpdateCoordinator[CurrentConsumptionCoordinatorResult]],
  OctopusEnergyElectricitySensor,
  RestoreSensor,
):
  """Sensor for displaying the current total electricity consumption."""

  def __init__(self, hass: HomeAssistant, coordinator, meter, point):
    """Init sensor."""
    CoordinatorEntity.__init__(self, coordinator)

    self._state = None
    self._last_reset = None

    OctopusEnergyElectricitySensor.__init__(self, hass, meter, point)

  @property
  def entity_registry_enabled_default(self) -> bool:
    """Return if the entity should be enabled when first added.

    This only applies when fist added to the entity registry.
    """
    return self._is_smart_meter

  @property
  def unique_id(self):
    """The id of the sensor."""
    return f"octopus_energy_electricity_{self._serial_number}_{self._mpan}_current_total_consumption"

  @property
  def name(self):
    """Name of the sensor."""
    return f"Current Total Consumption Electricity ({self._serial_number}/{self._mpan})"

  @property
  def device_class(self):
    """The type of sensor"""
    return SensorDeviceClass.ENERGY

  @property
  def state_class(self):
    """The state class of sensor"""
    return SensorStateClass.TOTAL_INCREASING

  @property
  def native_unit_of_measurement(self):
    """The unit of measurement of sensor"""
    return UnitOfEnergy.KILO_WATT_HOUR

  @property
  def icon(self):
    """Icon of the sensor."""
    return "mdi:lightning-bolt"

  @property
  def extra_state_attributes(self):
    """Attributes of the sensor."""
    return self._attributes

  @property
  def native_value(self):
    return self._state

  @callback
  def _handle_coordinator_update(self) -> None:
    """Retrieve the current days accumulative consumption"""
    current = now()
    consumption_result: CurrentConsumptionCoordinatorResult | None = (
      self.coordinator.data if self.coordinator is not None and self.coordinator.data is not None else None
    )
    consumption_data = consumption_result.data if consumption_result is not None else None

    if consumption_data is not None and len(consumption_data) > 0:
      _LOGGER.debug(f"Calculated total electricity consumption for '{self._mpan}/{self._serial_number}'...")

      if consumption_data[-1]["total_consumption"] is not None:
        self._state = (
          consumption_data[-1]["total_consumption"]
          if consumption_data[-1]["total_consumption"] is not None and consumption_data[-1]["total_consumption"] != 0
          else None
        )
        self._last_reset = current

        self._attributes = {
          "mpan": self._mpan,
          "serial_number": self._serial_number,
          "is_export": self._is_export,
          "is_smart_meter": self._is_smart_meter,
        }

    self._attributes = dict_to_typed_dict(self._attributes)
    super()._handle_coordinator_update()

  async def async_added_to_hass(self):
    """Call when entity about to be added to hass."""
    # If not None, we got an initial value.
    await super().async_added_to_hass()
    state = await self.async_get_last_state()
    last_sensor_state = await self.async_get_last_sensor_data()

    if state is not None and last_sensor_state is not None and self._state is None:
      self._state = None if state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN) else last_sensor_state.native_value
      self._attributes = dict_to_typed_dict(state.attributes)

      _LOGGER.debug(f"Restored state: {self._state}")
