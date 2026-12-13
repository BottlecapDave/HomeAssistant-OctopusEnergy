import logging
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Any

from homeassistant.util.dt import (now, as_utc)
from homeassistant.helpers.update_coordinator import (
  DataUpdateCoordinator
)
from homeassistant.helpers import issue_registry as ir

from ..const import (
  CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES,
  COORDINATOR_REFRESH_IN_SECONDS,
  DATA_ACCOUNT_COORDINATOR,
  DOMAIN,
  DATA_CLIENT,
  DATA_ELECTRICITY_RATES_COORDINATOR_KEY,
  DATA_ELECTRICITY_RATES_KEY,
  DATA_ACCOUNT,
  DATA_INTELLIGENT_DISPATCHES,
  DATA_POWER_UP_DOWN_SESSIONS,
  EVENT_ELECTRICITY_CURRENT_DAY_RATES,
  EVENT_ELECTRICITY_NEXT_DAY_RATES,
  EVENT_ELECTRICITY_PREVIOUS_DAY_RATES,
  REFRESH_RATE_IN_MINUTES_RATES,
  REPAIR_NO_ACTIVE_TARIFF,
  REPAIR_UNIQUE_RATES_CHANGED_KEY,
)

from ..api_client import ApiException, OctopusEnergyApiClient
from ..coordinators.intelligent_dispatches import IntelligentDispatchesCoordinatorResult
from ..coordinators.power_up_down_sessions import PowerUpDownSessionsCoordinatorResult
from ..utils import Tariff, private_rates_to_public_rates
from . import BaseCoordinatorResult, clear_rates_empty, combine_rates, get_electricity_meter_tariff, raise_rate_events, raise_rates_empty
from ..intelligent import adjust_intelligent_rates, is_intelligent_product
from ..octoplus import adjust_weekend_happy_hour_rates
from ..utils.rate_information import get_unique_rates, has_peak_rates
from ..utils.tariff_cache import async_save_cached_tariff_total_unique_rates
from ..utils.repairs import safe_repair_key

_LOGGER = logging.getLogger(__name__)

class ElectricityRatesCoordinatorResult(BaseCoordinatorResult):
  rates: list
  original_rates: list
  rates_last_adjusted: datetime

  def __init__(self, last_evaluated: datetime, request_attempts: int, rates: list, original_rates: list = None, rates_last_adjusted: datetime = None, last_retrieved: datetime | None = None, last_error: Exception | None = None):
    super().__init__(last_evaluated, request_attempts, REFRESH_RATE_IN_MINUTES_RATES, last_retrieved, last_error)
    self.rates = rates
    self.original_rates = original_rates if original_rates is not None else rates
    self.rates_last_adjusted = rates_last_adjusted if rates_last_adjusted else last_evaluated

async def async_refresh_electricity_rates_data(
    current: datetime,
    client: OctopusEnergyApiClient,
    account_info,
    target_mpan: str,
    target_serial_number: str,
    is_smart_meter: bool,
    is_export_meter: bool,
    existing_rates_result: ElectricityRatesCoordinatorResult | None,
    dispatches_results: dict[str, IntelligentDispatchesCoordinatorResult],
    fire_event: Callable[[str, "dict[str, Any]"], None],
    tariff_override = None,
    unique_rates_changed: Callable[[Tariff, int], Awaitable[None]] = None,
    raise_no_active_rate: Callable[[], Awaitable[None]] = None,
    remove_no_active_rate: Callable[[], Awaitable[None]] = None,
    intelligent_rate_mode: str = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES,
    raise_rates_empty: Callable[[Tariff], None] = None,
    clear_rates_empty: Callable[[Tariff], None] = None,
    minimum_dispatch_duration_in_minutes: int = 0,
    enforce_intelligent_cap: bool = False,
    power_up_down_sessions_result: PowerUpDownSessionsCoordinatorResult | None = None
  ) -> ElectricityRatesCoordinatorResult: 
  if (account_info is not None):
    period_from = as_utc((current - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0))
    period_to = as_utc((current + timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0))

    tariff = get_electricity_meter_tariff(current, account_info, target_mpan, target_serial_number) if tariff_override is None else tariff_override
    if tariff is None:
      if raise_no_active_rate is not None:
        await raise_no_active_rate()
      return None
    elif remove_no_active_rate is not None:
      await remove_no_active_rate()
    
    # We'll calculate the wrong value if we don't have our intelligent dispatches
    if is_intelligent_product(tariff.product):
      missing_dispatches = False
      if dispatches_results is None:
        missing_dispatches = True
      else:
        for dispatch_result in dispatches_results.values():
          if dispatch_result is None or dispatch_result.dispatches is None:
            missing_dispatches = True
            break

      if missing_dispatches:
        _LOGGER.debug("Dispatches not available for intelligent tariff. Using existing rate information")
        return existing_rates_result

    new_rates = None
    raised_exception = None
    if (existing_rates_result is None or current >= existing_rates_result.next_refresh):
      adjusted_period_from = period_from
      is_new_tariff = True
      if existing_rates_result is not None and existing_rates_result.original_rates is not None and len(existing_rates_result.original_rates) > 0:
        is_new_tariff = existing_rates_result.original_rates[-1]["tariff_code"] != tariff.code
        if is_new_tariff == False:
          adjusted_period_from = existing_rates_result.original_rates[-1]["end"]

          # Rates are retrieved ahead of time, and can change after we've cached them without the tariff code changing
          # (e.g. a price change that's published after we've retrieved the rates). Therefore if we're about to request
          # missing rates and we haven't retrieved any rates yet today, we request the rates for the current day again
          # as part of the same request.
          current_day_start = as_utc(current.replace(hour=0, minute=0, second=0, microsecond=0))
          if adjusted_period_from < period_to and existing_rates_result.last_retrieved < current_day_start:
            adjusted_period_from = min(adjusted_period_from, current_day_start)

      last_retrieved = None
      if adjusted_period_from < period_to:
        try:
          new_rates = await client.async_get_electricity_rates(tariff.product, tariff.code, is_smart_meter, adjusted_period_from, period_to)
        except Exception as e:
          if isinstance(e, ApiException) == False:
            raise
          
          _LOGGER.debug(f'Failed to retrieve electricity rates for {target_mpan}/{target_serial_number} ({tariff.code})')
          raised_exception = e

        new_rates = combine_rates(existing_rates_result.original_rates if existing_rates_result is not None and is_new_tariff == False else [], new_rates, period_from, period_to)
      else:
        _LOGGER.info('All required rates present, so using cached rates')
        new_rates = existing_rates_result.original_rates
        last_retrieved = existing_rates_result.last_retrieved
      
      if new_rates is not None:
        _LOGGER.debug(f'Electricity rates retrieved for {target_mpan}/{target_serial_number} ({tariff.code});')

        if len(new_rates) == 0 and raise_rates_empty is not None:
          raise_rates_empty(tariff)
        elif clear_rates_empty is not None:
          clear_rates_empty(tariff)
        
        original_rates = new_rates.copy()
        original_rates.sort(key=lambda rate: (rate["start"].timestamp(), rate["start"].fold))
        
        if is_export_meter == False and dispatches_results is not None:
          for key, dispatch_result in dispatches_results.items():
            if dispatch_result is not None and dispatch_result.dispatches is not None:
              new_rates = adjust_intelligent_rates(new_rates,
                                                   dispatch_result.dispatches.planned,
                                                   dispatch_result.dispatches.started,
                                                   dispatch_result.dispatches.started_actual,
                                                   intelligent_rate_mode,
                                                   minimum_dispatch_duration_in_minutes,
                                                   enforce_intelligent_cap)
          
              _LOGGER.debug(f"Rates adjusted: {new_rates}; device id: {key} dispatches: {dispatch_result.dispatches.to_dict()}")

        if is_export_meter == False and power_up_down_sessions_result is not None:
          new_rates = adjust_weekend_happy_hour_rates(new_rates, power_up_down_sessions_result.joined_power_up_events)

        # Sort our rates again _just in case_
        new_rates.sort(key=lambda rate: (rate["start"].timestamp(), rate["start"].fold))
        
        raise_rate_events(current,
                          private_rates_to_public_rates(new_rates),
                          existing_rates_result.rates_last_adjusted if existing_rates_result is not None else current,
                          private_rates_to_public_rates(existing_rates_result.rates) if existing_rates_result is not None and existing_rates_result.rates is not None else [],
                          { "mpan": target_mpan, "serial_number": target_serial_number, "tariff_code": tariff.code },
                          fire_event,
                          EVENT_ELECTRICITY_PREVIOUS_DAY_RATES,
                          EVENT_ELECTRICITY_CURRENT_DAY_RATES,
                          EVENT_ELECTRICITY_NEXT_DAY_RATES)
        
        current_unique_rates = len(get_unique_rates(current, original_rates))
        previous_unique_rates = len(get_unique_rates(current, existing_rates_result.original_rates)) if existing_rates_result is not None and existing_rates_result.original_rates is not None else None

        # Check if rates have changed
        if ((has_peak_rates(current_unique_rates) and has_peak_rates(previous_unique_rates) == False) or
            (has_peak_rates(current_unique_rates) == False and has_peak_rates(previous_unique_rates)) or
            (has_peak_rates(current_unique_rates) and has_peak_rates(previous_unique_rates) and current_unique_rates != previous_unique_rates)):
          if previous_unique_rates is not None and unique_rates_changed is not None:
            await unique_rates_changed(tariff, current_unique_rates)
        
        return ElectricityRatesCoordinatorResult(current, 1, new_rates, original_rates, current, last_retrieved)
      
      result = None
      if (existing_rates_result is not None):
        result = ElectricityRatesCoordinatorResult(
          existing_rates_result.last_evaluated,
          existing_rates_result.request_attempts + 1,
          existing_rates_result.rates,
          existing_rates_result.original_rates,
          existing_rates_result.rates_last_adjusted,
          existing_rates_result.last_retrieved,
          last_error=raised_exception
        )

        if (result.request_attempts == 2):
          _LOGGER.warning(f"Failed to retrieve new electricity rates for {target_mpan}/{target_serial_number} - using cached rates. See diagnostics sensor for more information.")
      else:
        # We want to force into our fallback mode
        result = ElectricityRatesCoordinatorResult(
          current - timedelta(minutes=REFRESH_RATE_IN_MINUTES_RATES),
          2,
          None,
          None,
          None,
          last_retrieved,
          last_error=raised_exception
        )
        _LOGGER.warning(f"Failed to retrieve new electricity rates for {target_mpan}/{target_serial_number}. See diagnostics sensor for more information.")

      return result
    
    # While we might have updated completed dispatches when planned dispatches isn't supported, 
    # these can wait as they only power previous consumption costs which can be recalculated with a delay
    elif (is_export_meter == False and 
          existing_rates_result is not None and 
          (dispatches_results is not None or power_up_down_sessions_result is not None)):
      
      rates_adjusted = False
      dispatches_updated = dispatches_results is not None and next((dispatch_result for _, dispatch_result in dispatches_results.items() if dispatch_result is not None and dispatch_result.last_evaluated > existing_rates_result.rates_last_adjusted), None) is not None
      power_up_down_sessions_updated = power_up_down_sessions_result is not None and power_up_down_sessions_result.last_evaluated > existing_rates_result.rates_last_adjusted
      if dispatches_updated or power_up_down_sessions_updated:
        new_rates = existing_rates_result.original_rates.copy()
        if dispatches_results is not None:
          for key, dispatch_result in dispatches_results.items():
            if dispatch_result is not None and dispatch_result.dispatches is not None:
              new_rates = adjust_intelligent_rates(new_rates,
                                                  dispatch_result.dispatches.planned,
                                                  dispatch_result.dispatches.started,
                                                  dispatch_result.dispatches.started_actual,
                                                  intelligent_rate_mode,
                                                  minimum_dispatch_duration_in_minutes,
                                                  enforce_intelligent_cap)
              _LOGGER.debug(f"Rates adjusted: {new_rates}; device id: {key} dispatches: {dispatch_result.dispatches.to_dict()}")

        if power_up_down_sessions_result is not None:
          new_rates = adjust_weekend_happy_hour_rates(new_rates, power_up_down_sessions_result.joined_power_up_events)

        # Sort our rates again _just in case_
        new_rates.sort(key=lambda rate: (rate["start"].timestamp(), rate["start"].fold))

        # Octoplus sessions are re-evaluated regularly, so only treat them as an adjustment if they've changed our rates
        rates_adjusted = dispatches_updated or new_rates != existing_rates_result.rates
    
      if rates_adjusted:
        
        raise_rate_events(current,
                          private_rates_to_public_rates(new_rates),
                          existing_rates_result.rates_last_adjusted if existing_rates_result is not None else current,
                          private_rates_to_public_rates(existing_rates_result.rates) if existing_rates_result is not None and existing_rates_result.rates is not None else [],
                          { "mpan": target_mpan, "serial_number": target_serial_number, "tariff_code": tariff.code, "intelligent_dispatches_updated": dispatches_updated },
                          fire_event,
                          EVENT_ELECTRICITY_PREVIOUS_DAY_RATES,
                          EVENT_ELECTRICITY_CURRENT_DAY_RATES,
                          EVENT_ELECTRICITY_NEXT_DAY_RATES)
        
        return ElectricityRatesCoordinatorResult(
          existing_rates_result.last_evaluated,
          existing_rates_result.request_attempts,
          new_rates,
          existing_rates_result.original_rates,
          current,
          existing_rates_result.last_retrieved,
          last_error=existing_rates_result.last_error
        )

  return existing_rates_result

async def async_update_unique_rates(hass, account_id: str, tariff: Tariff, total_unique_rates: int):
  await async_save_cached_tariff_total_unique_rates(hass, tariff.code, total_unique_rates)
  ir.async_create_issue(
    hass,
    DOMAIN,
    safe_repair_key(REPAIR_UNIQUE_RATES_CHANGED_KEY, account_id),
    is_fixable=False,
    severity=ir.IssueSeverity.WARNING,
    translation_key="electricity_unique_rates_updated",
    translation_placeholders={ "account_id": account_id },
  )

async def async_raise_no_active_tariff(hass, account_id: str, mpan: str, serial_number: str):
  ir.async_create_issue(
    hass,
    DOMAIN,
    safe_repair_key(REPAIR_NO_ACTIVE_TARIFF, mpan, serial_number),
    is_fixable=False,
    severity=ir.IssueSeverity.ERROR,
    learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/repairs/no_active_tariff",
    translation_key="no_active_tariff",
    translation_placeholders={ "account_id": account_id, "mpan_mprn": mpan, "serial_number": serial_number, "meter_type": "Electricity" }
  )

async def async_remove_no_active_tariff(hass, mprn: str, serial_number: str):
  ir.async_delete_issue(
    hass,
    DOMAIN,
    safe_repair_key(REPAIR_NO_ACTIVE_TARIFF, mprn, serial_number)
  )

async def async_setup_electricity_rates_coordinator(hass,
                                                    account_id: str,
                                                    target_mpan: str,
                                                    target_serial_number: str,
                                                    is_smart_meter: bool,
                                                    is_export_meter: bool,
                                                    intelligent_rate_mode: str,
                                                    tariff_override = None,
                                                    minimum_dispatch_duration_in_minutes: int = 0,
                                                    enforce_intelligent_cap: bool = False,
                                                    weekend_happy_hour_free_rates: bool = False):
  key = DATA_ELECTRICITY_RATES_KEY.format(target_mpan, target_serial_number)

  # Reset data rates as we might have new information
  hass.data[DOMAIN][account_id][key] = None
  
  async def async_update_electricity_rates_data():
    """Fetch data from API endpoint."""
    account_coordinator = hass.data[DOMAIN][account_id][DATA_ACCOUNT_COORDINATOR]
    if account_coordinator is not None:
      await account_coordinator.async_request_refresh()

    # Delete legacy issues
    ir.async_delete_issue(hass, DOMAIN, REPAIR_UNIQUE_RATES_CHANGED_KEY.format(account_id))
    ir.async_delete_issue(hass, DOMAIN, REPAIR_NO_ACTIVE_TARIFF.format(target_mpan, target_serial_number))

    current = now()
    client: OctopusEnergyApiClient = hass.data[DOMAIN][account_id][DATA_CLIENT]
    account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT] if DATA_ACCOUNT in hass.data[DOMAIN][account_id] else None
    account_info = account_result.account if account_result is not None else None

    dispatches: dict[str, IntelligentDispatchesCoordinatorResult] = hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES]
    rates: ElectricityRatesCoordinatorResult | None = hass.data[DOMAIN][account_id][key] if key in hass.data[DOMAIN][account_id] else None
    power_up_down_sessions: PowerUpDownSessionsCoordinatorResult | None = (hass.data[DOMAIN][account_id][DATA_POWER_UP_DOWN_SESSIONS]
                                                                           if weekend_happy_hour_free_rates and DATA_POWER_UP_DOWN_SESSIONS in hass.data[DOMAIN][account_id]
                                                                           else None)

    hass.data[DOMAIN][account_id][key] = await async_refresh_electricity_rates_data(
      current,
      client,
      account_info,
      target_mpan,
      target_serial_number,
      is_smart_meter,
      is_export_meter,
      rates,
      dispatches,
      hass.bus.async_fire,
      tariff_override,
      lambda tariff, total_unique_rates: async_update_unique_rates(hass, account_id, tariff, total_unique_rates),
      lambda: async_raise_no_active_tariff(hass, account_id, target_mpan, target_serial_number),
      lambda: async_remove_no_active_tariff(hass, target_mpan, target_serial_number),
      intelligent_rate_mode,
      lambda tariff: raise_rates_empty(hass, account_id, tariff, target_mpan, target_serial_number, True),
      lambda tariff: clear_rates_empty(hass, account_id, tariff),
      minimum_dispatch_duration_in_minutes,
      enforce_intelligent_cap,
      power_up_down_sessions
    )

    return hass.data[DOMAIN][account_id][key]

  coordinator_key = DATA_ELECTRICITY_RATES_COORDINATOR_KEY.format(target_mpan, target_serial_number)
  hass.data[DOMAIN][account_id][coordinator_key] = DataUpdateCoordinator(
    hass,
    _LOGGER,
    name=key,
    update_method=async_update_electricity_rates_data,
    # Because of how we're using the data, we'll update every minute, but we will only actually retrieve
    # data every 30 minutes
    update_interval=timedelta(seconds=COORDINATOR_REFRESH_IN_SECONDS),
    always_update=True
  )