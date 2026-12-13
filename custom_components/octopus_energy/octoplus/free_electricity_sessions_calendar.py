from datetime import datetime
import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import generate_entity_id
from homeassistant.util.dt import (utcnow)

from homeassistant.helpers.update_coordinator import (
  CoordinatorEntity
)
from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEvent,
)
from homeassistant.helpers.restore_state import RestoreEntity

from . import (
  combine_events,
  current_octoplus_sessions_event,
  get_next_octoplus_sessions_event
)

from ..api_client.octoplus_session import BaseOctoplusSession
from ..octoplus.base import OctopusEnergyOctoplusSensor
from ..coordinators.power_up_down_sessions import PowerUpDownSessionsCoordinatorResult

_LOGGER = logging.getLogger(__name__)

class OctopusEnergyFreeElectricitySessionsCalendar(OctopusEnergyOctoplusSensor, CoordinatorEntity, CalendarEntity, RestoreEntity):
  """Sensor for determining if a free electricity session is active."""
  
  _unrecorded_attributes = frozenset({"data_last_retrieved"})

  def __init__(self, hass: HomeAssistant, coordinator, account_id: str):
    """Init sensor."""

    CoordinatorEntity.__init__(self, coordinator)
    OctopusEnergyOctoplusSensor.__init__(self, account_id)
  
    self._account_id = account_id
    self._event = None
    self._events = []

    self.entity_id = generate_entity_id("calendar.{}", self.unique_id, hass=hass)

  @property
  def unique_id(self):
    """The id of the sensor."""
    return f"octopus_energy_{self._account_id}_octoplus_free_electricity_session"
    
  @property
  def name(self):
    """Name of the sensor."""
    return f"Octoplus Free Electricity ({self._account_id})"
  
  @property
  def entity_registry_enabled_default(self) -> bool:
    """Return if the entity should be enabled when first added.

    This only applies when fist added to the entity registry.
    """
    return False
  
  @property
  def event(self) -> CalendarEvent | None:
    """Return the next upcoming event."""
    return self._event

  @property
  def calendar_summary(self):
    """Summary for calendar entries"""
    return f"Octopus Energy Free Electricity"
  
  def _to_calendar_event(self, event: BaseOctoplusSession) -> CalendarEvent:
    # Combined events can cover several types, so list the type of every session within the period
    event_types = dict.fromkeys(
      session.event_type
      for session in self._events
      if getattr(session, "event_type", None) is not None and session.start < event.end and session.end > event.start
    )
    return CalendarEvent(
      uid=event.id,
      summary=self.calendar_summary,
      start=event.start,
      end=event.end,
      description=", ".join(event_types) or None,
    )

  @callback
  def _handle_coordinator_update(self) -> None:
    """Determine if the user is in a free electricity session."""

    power_up_down_sessions: PowerUpDownSessionsCoordinatorResult = self.coordinator.data if self.coordinator is not None else None
    if (power_up_down_sessions is not None):
      self._events = power_up_down_sessions.joined_power_up_events
    else:
      self._events = []

    current_date = utcnow()
    current_event = current_octoplus_sessions_event(current_date, self._events)
    self._event = None
    if (current_event is not None):
      self._event = self._to_calendar_event(current_event)
    else:
      next_event = get_next_octoplus_sessions_event(current_date, self._events)
      if (next_event is not None):
        self._event = self._to_calendar_event(next_event)

    super()._handle_coordinator_update()

  async def async_get_events(
    self, hass, start_date: datetime, end_date: datetime
  ) -> list[CalendarEvent]:
    """Get all events in a specific time frame."""
    events = []
    if self._events is not None:
      for event in self._events:
        if event.start < end_date and event.end > start_date:
          events.append(event)

    return [self._to_calendar_event(event) for event in combine_events(events)]
