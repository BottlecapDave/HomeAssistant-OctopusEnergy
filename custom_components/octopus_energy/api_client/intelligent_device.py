from pydantic import BaseModel, ConfigDict, Field


class IntelligentDeviceCapabilitySupport(BaseModel):
  supportType: str


class IntelligentDeviceCapability(BaseModel):
  typename: str = Field(alias="__typename")
  capabilitySupport: IntelligentDeviceCapabilitySupport | None

  model_config = ConfigDict(populate_by_name=True)


class IntelligentDevice(BaseModel):
  id: str
  provider: str
  make: str
  model: str
  vehicleBatterySizeInKwh: float | None
  chargePointPowerInKw: float | None
  device_type: str
  capabilities: list[IntelligentDeviceCapability] | None
