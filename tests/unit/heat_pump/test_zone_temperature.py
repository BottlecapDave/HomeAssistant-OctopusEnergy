from importlib.util import find_spec, module_from_spec
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.components import climate


@pytest.mark.asyncio
async def test_set_temperature_accepts_hvac_mode_without_the_legacy_constant(monkeypatch):
  monkeypatch.delattr(climate, "ATTR_HVAC_MODE", raising=False)
  spec = find_spec("custom_components.octopus_energy.heat_pump.zone")
  assert spec is not None and spec.loader is not None
  module = module_from_spec(spec)
  spec.loader.exec_module(module)

  zone = module.OctopusEnergyHeatPumpZone.__new__(module.OctopusEnergyHeatPumpZone)
  zone._zone = SimpleNamespace(configuration=SimpleNamespace(code="living"))
  zone._client = Mock(async_set_heat_pump_zone_mode=AsyncMock())
  zone._account_id = "account"
  zone._heat_pump_id = "pump"
  zone._attr_preset_mode = climate.PRESET_BOOST
  zone.async_write_ha_state = Mock()

  await zone.async_set_temperature(temperature=21, hvac_mode=climate.HVACMode.HEAT)

  zone._client.async_set_heat_pump_zone_mode.assert_awaited_once_with("account", "pump", "living", "ON", 21)
  assert zone._attr_preset_mode == climate.PRESET_NONE
