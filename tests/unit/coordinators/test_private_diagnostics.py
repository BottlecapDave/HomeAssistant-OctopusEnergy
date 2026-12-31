"""Keep supplier data in application results, out of incidental diagnostics."""

import json
import logging
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.octopus_energy.api_client import RequestException, ServerException, TimeoutException
from custom_components.octopus_energy.api_client.intelligent_device import IntelligentDevice
from custom_components.octopus_energy.coordinators.intelligent_dispatches import (
  IntelligentDispatchesCoordinatorResult,
  IntelligentDispatchDataUpdateCoordinator,
)
from custom_components.octopus_energy.api_client.intelligent_dispatches import (
  IntelligentDispatches,
  IntelligentDispatchItem,
)
from custom_components.octopus_energy.coordinators import BaseCoordinatorResult, MultiCoordinatorEntity
from custom_components.octopus_energy.coordinators.current_consumption import CurrentConsumptionCoordinatorResult
from custom_components.octopus_energy.coordinators.electricity_rates import (
  ElectricityRatesCoordinatorResult,
  async_refresh_electricity_rates_data,
)
from custom_components.octopus_energy.coordinators.previous_consumption_and_rates import (
  PreviousConsumptionCoordinatorResult,
  async_fetch_consumption_and_rates,
)
from custom_components.octopus_energy.diagnostics import async_get_device_consumption_data, async_get_diagnostics
from custom_components.octopus_energy.intelligent.dispatching import OctopusEnergyIntelligentDispatching
from custom_components.octopus_energy.const import CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES
from custom_components.octopus_energy.utils import Tariff
from custom_components.octopus_energy.utils.consumption import calculate_current_consumption
from custom_components.octopus_energy.utils.error import exception_to_string
from custom_components.octopus_energy.statistics import get_statistic_ids_to_remove


NOW = datetime(2026, 11, 6, 12, tzinfo=timezone.utc)
PRIVATE = "SYNTHETIC-PRIVATE-TOKEN-4ef8"
DEVICE = "SYNTHETIC-PRIVATE-DEVICE-e186"
SERIAL = "SYNTHETIC-PRIVATE-METER-c3ea"
MODE = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES


@pytest.mark.parametrize(
  "error",
  [
    ValueError(PRIVATE),
    RequestException(PRIVATE, [PRIVATE]),
    PRIVATE,
  ],
)
def test_coordinator_logs_do_not_render_error_prose(error, caplog):
  with caplog.at_level(logging.DEBUG):
    result = BaseCoordinatorResult(NOW, 2, 5, last_error=error)

  assert result.last_error is error
  assert result.last_retrieved == NOW
  assert result.next_refresh > NOW
  assert PRIVATE not in caplog.text
  assert "request_attempts" in caplog.text


@pytest.mark.parametrize(
  "codes",
  [
    ["KT-CT-1139", PRIVATE],
    ["OE-0001"] * 12 + [PRIVATE],
    [PRIVATE, {"unexpected": PRIVATE}],
    PRIVATE,
    None,
  ],
)
def test_error_summary_only_accepts_bounded_machine_codes(codes):
  output = exception_to_string(RequestException(PRIVATE, codes))
  assert PRIVATE not in output
  assert output.count("OE-0001") <= 10
  if not isinstance(codes, list):
    assert output.endswith("UNKNOWN")
  if isinstance(codes, list) and codes[0] == "KT-CT-1139":
    assert "KT-CT-1139" in output


@pytest.mark.parametrize("error", [ServerException(PRIVATE), TimeoutException(PRIVATE), ValueError(PRIVATE)])
def test_error_summary_does_not_echo_other_exception_types(error):
  assert PRIVATE not in exception_to_string(error)


@pytest.mark.asyncio
async def test_diagnostic_failures_do_not_copy_exception_prose():
  client = Mock()
  client.async_get_smart_meter_consumption = AsyncMock(side_effect=ValueError(PRIVATE))
  assert PRIVATE not in await async_get_device_consumption_data(client, DEVICE)

  client.async_get_intelligent_devices = AsyncMock(return_value=[])
  client.async_get_heat_pump_ids = AsyncMock(return_value=["heat-pump"])
  client.async_get_heat_pump_configuration_and_status = AsyncMock(side_effect=RequestException(PRIVATE, [PRIVATE]))
  result = await async_get_diagnostics(
    client,
    "account",
    {
      "id": "account",
      "property_ids": [],
      "electricity_meter_points": [],
      "gas_meter_points": [],
    },
    None,
    lambda _mappings: {},
  )
  assert "Failed to retrieve" in result["heat_pumps"]["heat-pump"]
  assert PRIVATE not in json.dumps(result, default=str)

  expected = [{"consumption": 1.25, "unexpected": PRIVATE}]
  client.async_get_smart_meter_consumption = AsyncMock(return_value=expected)
  assert await async_get_device_consumption_data(client, DEVICE) is expected[0]


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.asyncio
async def test_previous_consumption_failure_preserves_fallback_without_logging_private_data(cached, caplog):
  error = RequestException(PRIVATE, [PRIVATE])
  client = Mock(async_get_electricity_consumption=AsyncMock(side_effect=error))
  previous = (
    PreviousConsumptionCoordinatorResult(NOW - timedelta(hours=2), 1, [{"consumption": 2}], [], 1) if cached else None
  )
  with caplog.at_level(logging.DEBUG):
    result = await async_fetch_consumption_and_rates(
      previous,
      NOW,
      {},
      client,
      DEVICE,
      SERIAL,
      True,
      True,
      Mock(),
    )
  assert result.last_error is error
  assert result.request_attempts == 2
  assert result.consumption is (previous.consumption if previous is not None else None)
  assert any(record.levelno == logging.WARNING for record in caplog.records)
  for value in (PRIVATE, DEVICE, SERIAL):
    assert value not in caplog.text


def test_consumption_calculation_keeps_data_out_of_logs(caplog):
  rows = [{"consumption": 1.25, "unexpected": PRIVATE}, {"consumption": 2.75}]
  original = deepcopy(rows)
  data = CurrentConsumptionCoordinatorResult(NOW, 1, 30, rows)
  with caplog.at_level(logging.DEBUG):
    result = calculate_current_consumption(NOW, data, 0, NOW - timedelta(minutes=1), 1)
  assert result.state == 3
  assert result.total_consumption == 4
  assert rows == original
  assert PRIVATE not in caplog.text
  assert "consumption" in caplog.text.lower()


@pytest.mark.parametrize("cached", [False, True])
@pytest.mark.parametrize("enforce_cap", [False, True])
@pytest.mark.asyncio
async def test_rate_adjustment_keeps_dispatch_payloads_and_ids_out_of_logs(cached, enforce_cap, caplog):
  start = NOW.replace(hour=0)
  rates = [
    {
      "start": start + timedelta(minutes=30 * i),
      "end": start + timedelta(minutes=30 * (i + 1)),
      "value_inc_vat": 10 if i == 0 else 30,
      "tariff_code": "E-1R-TEST-A",
      "is_capped": False,
    }
    for i in range(144)
  ]
  dispatch = IntelligentDispatchItem(NOW, NOW + timedelta(minutes=30), 3.75, "smart-charge", PRIVATE)
  dispatches = IntelligentDispatches("SMART_CONTROL_IN_PROGRESS", [dispatch], [])
  existing = ElectricityRatesCoordinatorResult(NOW, 1, rates, rates, NOW - timedelta(minutes=1)) if cached else None
  dispatch_result = cast(
    IntelligentDispatchesCoordinatorResult, SimpleNamespace(last_evaluated=NOW, dispatches=dispatches)
  )
  client = Mock(async_get_electricity_rates=AsyncMock(return_value=rates))
  events = Mock()
  with caplog.at_level(logging.DEBUG):
    result = await async_refresh_electricity_rates_data(
      NOW,
      client,
      {},
      DEVICE,
      SERIAL,
      True,
      False,
      existing,
      {DEVICE: dispatch_result},
      events,
      tariff_override=Tariff("TEST", "E-1R-TEST-A"),
      intelligent_rate_mode=MODE,
      enforce_intelligent_cap=enforce_cap,
    )
  assert result is not None and result.rates is not None
  adjusted = next(rate for rate in result.rates if rate["start"] == NOW)
  assert adjusted["is_intelligent_adjusted"] is True
  assert adjusted["value_inc_vat"] == 10
  assert events.called
  assert dispatch.location == PRIVATE and dispatch.source == "smart-charge"
  for value in (PRIVATE, DEVICE, SERIAL, "AT_HOME", "3.75", "2026-11-06 12:30:00"):
    assert value not in caplog.text
  assert "Rates adjusted" in caplog.text


def test_inactive_meter_statistics_keep_operational_ids_out_of_logs(caplog):
  account = {
    "electricity_meter_points": [
      {"mpan": DEVICE, "agreements": [], "meters": [{"serial_number": SERIAL, "is_export": False}]}
    ],
    "gas_meter_points": [],
  }
  with caplog.at_level(logging.INFO):
    result = get_statistic_ids_to_remove(NOW, account)
  assert len(result) == 3
  assert all(DEVICE in item and SERIAL in item for item in result)
  assert DEVICE not in caplog.text and SERIAL not in caplog.text


@pytest.mark.parametrize("has_data", [False, True])
def test_dispatch_sensor_updates_without_dumping_dispatches(has_data, caplog):
  sensor = object.__new__(OctopusEnergyIntelligentDispatching)
  dispatch = IntelligentDispatchItem(
    NOW - timedelta(minutes=5), NOW + timedelta(minutes=25), 3.75, "smart-charge", PRIVATE
  )
  sensor.coordinator = cast(
    IntelligentDispatchDataUpdateCoordinator,
    SimpleNamespace(
      data=SimpleNamespace(dispatches=IntelligentDispatches("SMART_CONTROL_IN_PROGRESS", [dispatch], []))
      if has_data
      else None
    ),
  )
  sensor._device = cast(
    IntelligentDevice, SimpleNamespace(provider="OCTOPUS", vehicleBatterySizeInKwh=60, chargePointPowerInKw=None)
  )
  sensor._state = None
  sensor._intelligent_rate_mode = MODE
  sensor._manually_refresh_dispatches = False
  sensor._minimum_dispatch_duration_in_minutes = 0
  with (
    caplog.at_level(logging.DEBUG),
    patch("custom_components.octopus_energy.intelligent.dispatching.utcnow", return_value=NOW),
    patch.object(MultiCoordinatorEntity, "_handle_coordinator_update"),
  ):
    sensor._handle_coordinator_update()
  assert sensor.is_on is has_data
  if has_data:
    assert sensor.extra_state_attributes["planned_dispatches"][0]["location"] == PRIVATE
  for value in (PRIVATE, "AT_HOME", "3.75", "2026, 11, 6, 11, 55"):
    assert value not in caplog.text


@pytest.mark.parametrize(
  "error",
  [
    RequestException(PRIVATE, [PRIVATE]),
    "Maximum requests of 20/hour reached. Will reset after 2026-11-06 13:00:00+00:00",
  ],
)
@pytest.mark.asyncio
async def test_manual_dispatch_failure_uses_safe_error_summary_and_preserves_local_rate_limit(error):
  sensor = object.__new__(OctopusEnergyIntelligentDispatching)
  sensor.coordinator = cast(
    IntelligentDispatchDataUpdateCoordinator,
    SimpleNamespace(refresh_dispatches=AsyncMock(return_value=SimpleNamespace(last_error=error))),
  )
  with pytest.raises(ServiceValidationError) as caught:
    await sensor.async_refresh_dispatches()
  assert PRIVATE not in str(caught.value)
  if isinstance(error, str):
    assert str(caught.value) == error
