from datetime import time

from custom_components.octopus_energy.api_client.intelligent_device import IntelligentDevice


def test_when_valid_dictionary_returned_then_it_can_be_parsed_into_intelligent_device_object():
  # Arrange
  data = {
    "id": "00000000-0000-0000-0000-000000000001",
    "provider": "OCTOPUS",
    "make": "make",
    "model": "model",
    "vehicleBatterySizeInKwh": 60.0,
    "chargePointPowerInKw": 1,
    "device_type": "ELECTRIC_VEHICLES",
    "capabilities": [{"__typename": "SomeType", "capabilitySupport": {"supportType": "REQUIRED"}}],
  }

  # Act
  result = IntelligentDevice.model_validate(data)

  # Assert
  assert result is not None

  assert result.id == "00000000-0000-0000-0000-000000000001"
  assert result.provider is not None
  assert result.provider == "OCTOPUS"
  assert result.make == "make"
  assert result.model == "model"
  assert result.vehicleBatterySizeInKwh == 60.0
  assert result.chargePointPowerInKw == 1
  assert result.device_type == "ELECTRIC_VEHICLES"
  assert result.capabilities is not None
  assert len(result.capabilities) == 1
  assert result.capabilities[0].typename == "SomeType"
  assert result.capabilities[0].capabilitySupport is not None
  assert result.capabilities[0].capabilitySupport.supportType == "REQUIRED"
