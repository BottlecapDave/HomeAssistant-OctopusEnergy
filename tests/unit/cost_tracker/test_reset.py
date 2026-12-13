from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from custom_components.octopus_energy.const import (
  CONFIG_COST_TRACKER_MONTH_DAY_RESET,
  CONFIG_COST_TRACKER_NAME,
  CONFIG_COST_TRACKER_TARGET_ENTITY_ID,
  CONFIG_COST_TRACKER_WEEKDAY_RESET,
)
from custom_components.octopus_energy.cost_tracker.cost_tracker_month import OctopusEnergyCostTrackerMonthSensor
from custom_components.octopus_energy.cost_tracker.cost_tracker_week import OctopusEnergyCostTrackerWeekSensor

def create_sensor(sensor_type, reset_config: dict):
  config = {
    CONFIG_COST_TRACKER_NAME: "washing_machine",
    CONFIG_COST_TRACKER_TARGET_ENTITY_ID: "sensor.washing_machine",
    **reset_config,
  }
  with (
    patch(f"{sensor_type.__module__}.generate_entity_id", return_value="sensor.washing_machine_cost"),
    patch("custom_components.octopus_energy.cost_tracker.base.async_entity_id_to_device", return_value=None),
  ):
    return sensor_type(None, None, config, None, "washing_machine")

def add_cost(sensor, current: datetime):
  sensor._state = 1.5
  sensor._attributes["total_consumption"] = 2
  sensor._attributes["accumulated_data"] = [{ "start": current, "consumption": 2, "cost": 1.5 }]

@pytest.mark.parametrize("weekday_reset", [0, 3])
def test_week_tracker_resets_on_every_reset_day(weekday_reset):
  sensor = create_sensor(OctopusEnergyCostTrackerWeekSensor, { CONFIG_COST_TRACKER_WEEKDAY_RESET: weekday_reset })

  # Started mid-week, a day before the reset day
  current = datetime(2026, 11, 2, 12) + timedelta(days=(weekday_reset - 1) % 7)
  sensor._reset_if_new_week(current)

  for week in range(3):
    reset_day = current + timedelta(days=1 + week * 7)
    assert reset_day.weekday() == weekday_reset
    add_cost(sensor, reset_day - timedelta(days=1))

    assert sensor._reset_if_new_week(reset_day) == True
    assert sensor._state == 0
    assert sensor._attributes["total_consumption"] == 0
    assert sensor._attributes["accumulated_data"] == []
    assert sensor._last_reset == reset_day.replace(hour=0)

    # Only once on the reset day itself
    add_cost(sensor, reset_day)
    assert sensor._reset_if_new_week(reset_day + timedelta(hours=6)) == False
    assert sensor._state == 1.5

@pytest.mark.parametrize("month_day_reset", [1, 15])
def test_month_tracker_resets_on_every_reset_day(month_day_reset):
  sensor = create_sensor(OctopusEnergyCostTrackerMonthSensor, { CONFIG_COST_TRACKER_MONTH_DAY_RESET: month_day_reset })

  # Started on a day that isn't the reset day
  sensor._reset_if_new_month(datetime(2026, 10, 20, 12))

  for month in [11, 12, 1]:
    reset_day = datetime(2027 if month == 1 else 2026, month, month_day_reset, 12)
    add_cost(sensor, reset_day - timedelta(days=1))

    assert sensor._reset_if_new_month(reset_day) == True
    assert sensor._state == 0
    assert sensor._attributes["total_consumption"] == 0
    assert sensor._attributes["accumulated_data"] == []
    assert sensor._last_reset == reset_day.replace(hour=0)

    # Only once on the reset day itself
    add_cost(sensor, reset_day)
    assert sensor._reset_if_new_month(reset_day + timedelta(hours=6)) == False
    assert sensor._state == 1.5
