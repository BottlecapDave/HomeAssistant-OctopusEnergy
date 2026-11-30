from pydantic import BaseModel

class IntelligentDeviceCapabilitySupport(BaseModel):
  supportType: str

class IntelligentDeviceCapability(BaseModel):
  __typename: str
  capabilitySupport: IntelligentDeviceCapabilitySupport | None

class IntelligentDevice(BaseModel):
  id: str
  provider: str
  make: str
  model: str
  vehicleBatterySizeInKwh: float | None
  chargePointPowerInKw: float | None
  device_type: str
  capabilities: list[str] | None