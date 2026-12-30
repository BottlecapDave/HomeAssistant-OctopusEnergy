import logging
from homeassistant.helpers import storage
from pydantic import BaseModel

from ..api_client.free_electricity_sessions import FreeElectricitySession
from ..api_client.saving_sessions import SavingSession

_LOGGER = logging.getLogger(__name__)
VERSION = "1"
KEY = "octopus_energy.{}_power_up_down"


class PowerUpDownStorage(BaseModel):
  available_power_down_events: list[SavingSession]
  available_power_up_events: list[SavingSession]
  # Defaulted so cache files saved before this was added still load
  joined_power_up_events: list[SavingSession | FreeElectricitySession] = []


async def async_load_cached_power_up_down(hass, account_id: str) -> PowerUpDownStorage | None:
  store = storage.Store(hass, VERSION, KEY.format(account_id))  # ty: ignore[invalid-argument-type]  # str version kept so existing cache files still load

  try:
    data = await store.async_load()
    if data is not None:
      _LOGGER.debug(f"Loaded cached power up/down data for {account_id}")
      return PowerUpDownStorage.model_validate(data)
  except:
    return None


async def async_save_cached_power_up_down(hass, account_id: str, power_up_down_storage: PowerUpDownStorage):
  if power_up_down_storage is not None:
    store = storage.Store(hass, VERSION, KEY.format(account_id))  # ty: ignore[invalid-argument-type]  # str version kept so existing cache files still load
    await store.async_save(power_up_down_storage.model_dump())
    _LOGGER.debug(f"Saved power up/down data for {account_id}")
