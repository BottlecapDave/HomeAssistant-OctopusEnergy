from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.octopus_energy.api_client.intelligent_device import IntelligentDevice
from custom_components.octopus_energy.diagnostics import async_get_diagnostics


@pytest.mark.asyncio
async def test_diagnostics_redacts_intelligent_device_id():
  client = Mock()
  client.async_get_intelligent_devices = AsyncMock(
    return_value=[
      IntelligentDevice(
        id="device-secret",
        provider="OCTOPUS",
        make="make",
        model="model",
        vehicleBatterySizeInKwh=60.0,
        chargePointPowerInKw=None,
        device_type="ELECTRIC_VEHICLES",
        capabilities=None,
      ),
    ]
  )
  client.async_get_intelligent_settings = AsyncMock(return_value=None)
  client.async_get_heat_pump_ids = AsyncMock(return_value=[])

  result = await async_get_diagnostics(
    client,
    "account-id",
    {
      "id": "account-id",
      "property_ids": [],
      "electricity_meter_points": [],
      "gas_meter_points": [],
    },
    None,
    lambda _redacted_mappings: {},
  )

  assert result["intelligent_devices"] == [
    {
    "id": "**REDACTED**",
    "provider": "OCTOPUS",
    "make": "make",
    "model": "model",
    "vehicleBatterySizeInKwh": 60.0,
    "chargePointPowerInKw": None,
    "device_type": "ELECTRIC_VEHICLES",
    "settings": None,
    "capabilities": None,
    }
  ]


@pytest.mark.asyncio
async def test_diagnostics_handles_server_error_when_retrieving_electricity_consumption():
  from custom_components.octopus_energy.api_client import ServerException

  client = Mock()
  client.async_get_electricity_consumption = AsyncMock(
    side_effect=ServerException("403 Forbidden")
  )
  client.async_get_intelligent_devices = AsyncMock(return_value=[])
  client.async_get_intelligent_settings = AsyncMock(return_value=None)
  client.async_get_heat_pump_ids = AsyncMock(return_value=[])

  result = await async_get_diagnostics(
    client,
    "account-id",
    {
      "id": "account-id",
      "property_ids": [],
      "electricity_meter_points": [
        {
          "mpan": "123",
          "meters": [{"serial_number": "ABC", "device_id": ""}],
        }
      ],
      "gas_meter_points": [],
    },
    None,
    lambda _redacted_mappings: {},
  )

  meter = result["account"]["electricity_meter_points"][0]["meters"][0]
  assert meter["latest_consumption_data"] == "failed to retrieve"
