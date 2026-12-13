from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.octopus_energy.api_client.free_electricity_sessions import FreeElectricitySession
from custom_components.octopus_energy.api_client.saving_sessions import SavingSession
from custom_components.octopus_energy.octoplus.power_up_calendar import OctopusEnergyPowerUpCalendar

def at(hour: int, minute: int = 0):
  return datetime(2026, 12, 13, hour, minute, tzinfo=timezone.utc)

def create_calendar(events: list, current: datetime):
  hass = HomeAssistant("/tmp")
  calendar = OctopusEnergyPowerUpCalendar(hass, Mock(data=SimpleNamespace(joined_power_up_events=events)), "A-12345678")
  with patch.object(calendar, "async_write_ha_state"):
    with patch("custom_components.octopus_energy.octoplus.free_electricity_sessions_calendar.utcnow", return_value=current):
      calendar._handle_coordinator_update()
  return calendar

@pytest.mark.asyncio
@pytest.mark.parametrize("current", [at(8), at(9, 30)])
async def test_when_adjacent_events_have_different_types_then_all_types_are_described(current):
  events = [
    SavingSession("1", None, at(9), at(10), None, event_type="WEEKEND_HAPPY_HOUR"),
    SavingSession("2", None, at(10), at(11), None, event_type="TURN_UP"),
    SavingSession("3", None, at(13), at(14), None, event_type="TURN_UP"),
  ]

  calendar = create_calendar(events, current)

  assert (calendar.event.uid, calendar.event.start, calendar.event.end) == ("1", at(9), at(11))
  assert calendar.event.description == "WEEKEND_HAPPY_HOUR, TURN_UP"

  calendar_events = await calendar.async_get_events(None, at(0), at(23))
  assert [(event.uid, event.start, event.end, event.description) for event in calendar_events] == [
    ("1", at(9), at(11), "WEEKEND_HAPPY_HOUR, TURN_UP"),
    ("3", at(13), at(14), "TURN_UP"),
  ]

@pytest.mark.asyncio
async def test_when_event_type_is_not_known_then_description_is_none():
  calendar = create_calendar([FreeElectricitySession("1", "1", at(9), at(10))], at(9, 30))

  assert calendar.event.description is None
