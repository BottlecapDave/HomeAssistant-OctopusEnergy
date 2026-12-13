import pytest
from datetime import timedelta

from homeassistant.util.dt import parse_datetime
from unit import create_rate_data
from custom_components.octopus_energy.api_client.saving_sessions import SavingSession
from custom_components.octopus_energy.octoplus import adjust_weekend_happy_hour_rates

period_from = parse_datetime("2026-12-13T00:00:00Z")
period_to = parse_datetime("2026-12-14T00:00:00Z")

def create_event(start: str, end: str, event_type: str | None):
  return SavingSession("1", None, parse_datetime(start), parse_datetime(end), 0, event_type=event_type)

@pytest.mark.asyncio
@pytest.mark.parametrize("rates,events",[
  (None, [create_event("2026-12-13T10:00:00Z", "2026-12-13T11:00:00Z", "WEEKEND_HAPPY_HOUR")]),
  ([], [create_event("2026-12-13T10:00:00Z", "2026-12-13T11:00:00Z", "WEEKEND_HAPPY_HOUR")]),
  (create_rate_data(period_from, period_to, [29.1]), None),
  (create_rate_data(period_from, period_to, [29.1]), []),
])
async def test_when_rates_or_events_missing_then_rates_returned_unchanged(rates, events):
  # Act
  result = adjust_weekend_happy_hour_rates(rates, events)

  # Assert
  assert result == rates

@pytest.mark.asyncio
@pytest.mark.parametrize("event_type",[
  None,
  "TURN_UP",
])
async def test_when_events_are_not_weekend_happy_hours_then_rates_not_adjusted(event_type: str | None):
  # Arrange
  rates = create_rate_data(period_from, period_to, [29.1])
  events = [create_event("2026-12-13T10:00:00Z", "2026-12-13T11:00:00Z", event_type)]

  # Act
  result = adjust_weekend_happy_hour_rates(rates, events)

  # Assert
  assert result == rates

@pytest.mark.asyncio
async def test_when_weekend_happy_hours_joined_then_covered_rates_are_free():
  # Arrange
  rates = create_rate_data(period_from, period_to, [29.1])
  original_rates = [rate.copy() for rate in rates]
  happy_hour_start = parse_datetime("2026-12-13T10:00:00Z")
  happy_hour_end = parse_datetime("2026-12-13T12:00:00Z")
  events = [
    create_event("2026-12-13T10:00:00Z", "2026-12-13T11:00:00Z", "WEEKEND_HAPPY_HOUR"),
    create_event("2026-12-13T11:00:00Z", "2026-12-13T12:00:00Z", "WEEKEND_HAPPY_HOUR"),
    create_event("2026-12-13T14:00:00Z", "2026-12-13T15:00:00Z", "TURN_UP"),
  ]

  # Act
  result = adjust_weekend_happy_hour_rates(rates, events)

  # Assert
  assert len(result) == len(rates)
  number_of_free_rates = 0
  for index, rate in enumerate(result):
    if rate["start"] >= happy_hour_start and rate["end"] <= happy_hour_end:
      assert rate["value_inc_vat"] == 0
      assert rate["start"] == rates[index]["start"]
      assert rate["end"] == rates[index]["end"]
      assert rate["tariff_code"] == rates[index]["tariff_code"]
      number_of_free_rates += 1
    else:
      assert rate == rates[index]

  assert number_of_free_rates == 4

  # Original rates are left untouched
  assert rates == original_rates

@pytest.mark.asyncio
async def test_when_weekend_happy_hour_only_partially_covers_rate_then_rate_not_adjusted():
  # Arrange
  rates = create_rate_data(period_from, period_to, [29.1])
  events = [create_event("2026-12-13T10:15:00Z", "2026-12-13T10:45:00Z", "WEEKEND_HAPPY_HOUR")]

  # Act
  result = adjust_weekend_happy_hour_rates(rates, events)

  # Assert
  assert result == rates
