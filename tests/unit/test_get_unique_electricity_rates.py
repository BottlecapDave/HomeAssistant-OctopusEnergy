from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

import pytest

from tests.unit import create_rate_data

from custom_components.octopus_energy.sensor import get_unique_electricity_rates
from custom_components.octopus_energy.utils import Tariff

current_date = datetime.strptime("2024-04-17T10:00:00Z", "%Y-%m-%dT%H:%M:%S%z")
tariff = Tariff("IOG-SMB-VAR-24-10-29", "E-1R-IOG-SMB-VAR-24-10-29-J")


async def call_get_unique_electricity_rates(rates):
  client = Mock()
  client.async_get_electricity_rates = AsyncMock(return_value=rates)
  save_cache = AsyncMock()

  with (
    patch("custom_components.octopus_energy.sensor.now", return_value=current_date),
    patch(
      "custom_components.octopus_energy.sensor.async_get_cached_tariff_total_unique_rates", AsyncMock(return_value=None)
    ),
    patch("custom_components.octopus_energy.sensor.async_save_cached_tariff_total_unique_rates", save_cache),
  ):
    result = await get_unique_electricity_rates(Mock(), client, tariff)

  return (result, save_cache)


@pytest.mark.asyncio
async def test_when_rates_available_then_unique_rates_returned_and_cached():
  period_from = datetime.strptime("2024-04-16T00:00:00Z", "%Y-%m-%dT%H:%M:%S%z")
  rates = create_rate_data(period_from, period_from + timedelta(days=1), [0.1, 0.2])

  # Act
  (result, save_cache) = await call_get_unique_electricity_rates(rates)

  # Assert
  assert result == 2
  save_cache.assert_awaited_once()
  assert save_cache.await_args.args[1:] == (tariff.code, 2)


@pytest.mark.asyncio
@pytest.mark.parametrize("rates", [None, []])
async def test_when_no_rates_available_then_single_unique_rate_returned_and_not_cached(rates):
  # Act
  (result, save_cache) = await call_get_unique_electricity_rates(rates)

  # Assert
  assert result == 1
  save_cache.assert_not_awaited()
