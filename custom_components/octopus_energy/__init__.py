import logging
from datetime import datetime, timedelta

import voluptuous as vol
import aiohttp
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from .api_client import user_agent_value
from .const import INTEGRATION_VERSION

from homeassistant.core import SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.components.recorder import get_instance
from homeassistant.util.dt import (utcnow, as_local)
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STOP
)
from homeassistant.helpers import (
  issue_registry as ir
)

from homeassistant.helpers.helper_integration import (
    async_remove_helper_config_entry_from_source_device,
)

from .api_client_home_pro import OctopusEnergyHomeProApiClient
from .coordinators.account import AccountCoordinatorResult, async_setup_account_info_coordinator
from .coordinators.intelligent_dispatches import IntelligentDispatchesCoordinatorResult, async_setup_intelligent_dispatches_coordinator
from .coordinators.intelligent_settings import async_setup_intelligent_settings_coordinator
from .coordinators.electricity_rates import async_setup_electricity_rates_coordinator
from .coordinators.power_up_down_sessions import async_setup_power_up_down_coordinators
from .statistics import get_statistic_ids_to_remove
from .intelligent import get_intelligent_features, mock_intelligent_devices
from .coordinators.heat_pump_configuration_and_status import HeatPumpCoordinatorResult, async_setup_heat_pump_coordinator
from .config.tariff_comparison import async_migrate_tariff_comparison_config

from .config.main import async_migrate_main_config
from .config.cost_tracker import async_migrate_cost_tracker_config, build_cost_tracker_unique_id
from .utils import get_active_tariff, get_tariff_parts
from .utils.debug_overrides import async_get_account_debug_override, async_get_meter_debug_override
from .utils.error import api_exception_to_string
from .storage.account import async_load_cached_account, async_save_cached_account
from .storage.clear_cache import clear_cache_files
from .storage.intelligent_device import async_load_cached_intelligent_devices, async_save_cached_intelligent_devices
from .storage.intelligent_dispatches import async_load_cached_intelligent_dispatches
from .storage.intelligent_dispatches_history import IntelligentDispatchesHistory, async_load_cached_intelligent_dispatches_history
from .api_client.intelligent_dispatches import IntelligentDispatches
from .discovery import DiscoveryManager
from .coordinators.intelligent_device import IntelligentDeviceCoordinatorResult, async_setup_intelligent_devices_coordinator
from .coordinators.charge_pack import ChargePackDispatchesCoordinatorResult, async_setup_charge_pack_coordinator
from .charge_pack import get_mock_charge_pack_device
from .storage.charge_pack import async_load_cached_charge_pack_devices, async_load_cached_charge_pack_history, async_save_cached_charge_pack_devices

from .heat_pump import get_mock_heat_pump_id, mock_heat_pump_status_and_configuration
from .storage.heat_pump import async_load_cached_heat_pump, async_save_cached_heat_pump
from .utils.repairs import safe_repair_key
from .storage.heat_pump_ids import async_load_cached_heat_pump_ids, async_save_cached_heat_pump_ids

from .const import (
  CONFIG_COST_TRACKER_MPAN,
  CONFIG_COST_TRACKER_TARGET_ENTITY_ID,
  CONFIG_DEFAULT_MINIMUM_DISPATCH_DURATION_IN_MINUTES,
  CONFIG_MAIN_AUTO_DISCOVER_COST_TRACKERS,
  CONFIG_MAIN_FAVOUR_DIRECT_DEBIT_RATES,
  CONFIG_KIND,
  CONFIG_KIND_ACCOUNT,
  CONFIG_KIND_ROLLING_TARGET_RATE,
  CONFIG_KIND_TARIFF_COMPARISON,
  CONFIG_KIND_COST_TRACKER,
  CONFIG_KIND_TARGET_RATE,
  CONFIG_MAIN_HOME_PRO_ADDRESS,
  CONFIG_MAIN_HOME_PRO_API_KEY,
  CONFIG_MAIN_HOME_PRO_SETTINGS,
  CONFIG_MAIN_INTELLIGENT_ENFORCE_CAP,
  CONFIG_MAIN_INTELLIGENT_MANUAL_DISPATCHES,
  CONFIG_MAIN_INTELLIGENT_MINIMUM_DISPATCH_DURATION_IN_MINUTES,
  CONFIG_MAIN_INTELLIGENT_RATE_MODE,
  CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES,
  CONFIG_MAIN_INTELLIGENT_SETTINGS,
  CONFIG_MAIN_OLD_API_KEY,
  CONFIG_MAIN_PRICE_CAP_SETTINGS,
  CONFIG_VERSION,
  DATA_DISCOVERY_MANAGER,
  DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_KEY,
  DATA_HEAT_PUMP_IDS,
  DATA_HOME_PRO_CLIENT,
  DATA_INTELLIGENT_DEVICES,
  DATA_INTELLIGENT_DISPATCHES,
  DATA_CHARGE_PACK_DEVICES,
  DATA_CHARGE_PACK_DISPATCHES,
  DATA_PREVIOUS_CONSUMPTION_COORDINATOR_KEY,
  DOMAIN,

  CONFIG_MAIN_API_KEY,
  CONFIG_ACCOUNT_ID,
  CONFIG_MAIN_ELECTRICITY_PRICE_CAP,
  CONFIG_MAIN_GAS_PRICE_CAP,

  DATA_CLIENT,
  DATA_ELECTRICITY_RATES_COORDINATOR_KEY,
  DATA_ACCOUNT,
  REFRESH_RATE_IN_MINUTES_INTELLIGENT,
  REPAIR_ACCOUNT_NOT_FOUND,
  REPAIR_INVALID_API_KEY,
  REPAIR_TARGET_RATE_NOT_SUPPORTED,
  REPAIR_UNIQUE_RATES_CHANGED_KEY,
  REPAIR_UNKNOWN_INTELLIGENT_PROVIDER
)

ACCOUNT_PLATFORMS = ["sensor", "binary_sensor", "number", "switch", "text", "time", "event", "select", "climate", "water_heater", "calendar"]
COST_TRACKER_PLATFORMS = ["sensor"]
TARIFF_COMPARISON_PLATFORMS = ["event", "sensor"]

from .api_client import ApiException, AuthenticationException, OctopusEnergyApiClient

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(minutes=1)

RUN_GRAPHQL_QUERY_MINIMUM_INTERVAL = timedelta(minutes=1)

async def async_remove_config_entry_device(
  hass, config_entry, device_entry
) -> bool:
  """Remove a config entry from a device."""
  return True

async def async_migrate_entry(hass, config_entry):
  """Migrate old entry."""
  if (config_entry.version < CONFIG_VERSION):
    _LOGGER.debug("Migrating from version %s", config_entry.version)

    new_data = dict(config_entry.data)
    title = config_entry.title
    unique_id = config_entry.unique_id

    # Move to reconfiguration from options
    if (config_entry.version <= 8 and new_data is not None and config_entry.options is not None):
      new_data.update(config_entry.options)

    if CONFIG_MAIN_API_KEY in new_data or CONFIG_MAIN_OLD_API_KEY in new_data or (CONFIG_KIND in new_data and new_data[CONFIG_KIND] == CONFIG_KIND_ACCOUNT):
      new_data = await async_migrate_main_config(config_entry.version, new_data)
      title = new_data[CONFIG_ACCOUNT_ID]
    elif CONFIG_KIND in new_data and new_data[CONFIG_KIND] == CONFIG_KIND_COST_TRACKER:
      new_data = await async_migrate_cost_tracker_config(config_entry.version, new_data, hass.config_entries.async_entries)

      if config_entry.version < 9:
        async_remove_helper_config_entry_from_source_device(
          hass,
          helper_config_entry_id=config_entry.entry_id,
          source_device_id=new_data[CONFIG_COST_TRACKER_TARGET_ENTITY_ID],
        )

      if config_entry.version < 12:
        unique_id = build_cost_tracker_unique_id(
          new_data[CONFIG_ACCOUNT_ID],
          new_data[CONFIG_COST_TRACKER_TARGET_ENTITY_ID],
          new_data[CONFIG_COST_TRACKER_MPAN]
        )

    elif CONFIG_KIND in new_data and new_data[CONFIG_KIND] == CONFIG_KIND_TARIFF_COMPARISON:
      new_data = await async_migrate_tariff_comparison_config(config_entry.version, new_data, hass.config_entries.async_entries)
    
    hass.config_entries.async_update_entry(config_entry, title=title, data=new_data, options={}, unique_id=unique_id, version=CONFIG_VERSION)

    _LOGGER.debug("Migration to version %s successful", config_entry.version)

  return True

async def _async_close_client(hass, account_id: str):
  if account_id in hass.data[DOMAIN]:
    if DATA_CLIENT in hass.data[DOMAIN][account_id]:
      _LOGGER.debug('Closing client...')
      client: OctopusEnergyApiClient = hass.data[DOMAIN][account_id][DATA_CLIENT]
      await client.async_close()
      _LOGGER.debug('Client closed.')

    if DATA_HOME_PRO_CLIENT in hass.data[DOMAIN][account_id]:
      _LOGGER.debug('Closing home pro client...')
      client: OctopusEnergyHomeProApiClient = hass.data[DOMAIN][account_id][DATA_HOME_PRO_CLIENT]
      await client.async_close()
      _LOGGER.debug('Home pro client closed.')

async def async_setup_entry(hass, entry):
  """This is called from the config flow."""
  hass.data.setdefault(DOMAIN, {})

  config = dict(entry.data)

  account_id = config[CONFIG_ACCOUNT_ID]
  hass.data[DOMAIN].setdefault(account_id, {})

  if config[CONFIG_KIND] == CONFIG_KIND_ACCOUNT:
    await async_setup_dependencies(hass, config, entry.entry_id)
    await hass.config_entries.async_forward_entry_setups(entry, ACCOUNT_PLATFORMS)

    async def async_close_connection(_) -> None:
      """Close client."""
      await _async_close_client(hass, account_id)

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, async_close_connection)
    )

    # If the main account has been reloaded, then reload all other entries to make sure they're referencing
    # the correct references (e.g. rate coordinators)
    child_entries = hass.config_entries.async_entries(DOMAIN, include_ignore=False)
    for child_entry in child_entries:
      child_entry_config = dict(child_entry.data)

      if child_entry_config[CONFIG_KIND] != CONFIG_KIND_ACCOUNT and child_entry_config[CONFIG_ACCOUNT_ID] == account_id:
        await hass.config_entries.async_reload(child_entry.entry_id)

    if CONFIG_MAIN_AUTO_DISCOVER_COST_TRACKERS in config and config[CONFIG_MAIN_AUTO_DISCOVER_COST_TRACKERS] == True:
      discovery_manager = DiscoveryManager(hass, account_id)
      await discovery_manager.async_setup()
      hass.data[DOMAIN][account_id][DATA_DISCOVERY_MANAGER] = discovery_manager
  
  elif (config[CONFIG_KIND] == CONFIG_KIND_TARGET_RATE or config[CONFIG_KIND] == CONFIG_KIND_ROLLING_TARGET_RATE):
    ir.async_create_issue(
      hass,
      DOMAIN,
      REPAIR_TARGET_RATE_NOT_SUPPORTED,
      is_fixable=False,
      severity=ir.IssueSeverity.ERROR,
      learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/migrations/target_timeframes",
      translation_key="target_rate_not_supported",
    )
    
  elif config[CONFIG_KIND] == CONFIG_KIND_COST_TRACKER:
    if DOMAIN not in hass.data or account_id not in hass.data[DOMAIN] or DATA_ACCOUNT not in hass.data[DOMAIN][account_id]:
      raise ConfigEntryNotReady("Account has not been setup")
    
    now = utcnow()
    account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT]
    account_info = account_result.account if account_result is not None else None
    for point in account_info["electricity_meter_points"]:
      # We only care about points that have active agreements
      electricity_tariff = get_active_tariff(now, point["agreements"])
      if electricity_tariff is not None:
        for meter in point["meters"]:
          mpan = point["mpan"]
          serial_number = meter["serial_number"]
          previous_consumption_coordinator_key = DATA_ELECTRICITY_RATES_COORDINATOR_KEY.format(mpan, serial_number)
          if previous_consumption_coordinator_key not in hass.data[DOMAIN][account_id]:
            raise ConfigEntryNotReady(f"Electricity rates have not been setup for {mpan}/{serial_number}")

    await hass.config_entries.async_forward_entry_setups(entry, COST_TRACKER_PLATFORMS)
  
  elif config[CONFIG_KIND] == CONFIG_KIND_TARIFF_COMPARISON:
    if DOMAIN not in hass.data or account_id not in hass.data[DOMAIN] or DATA_ACCOUNT not in hass.data[DOMAIN][account_id]:
      raise ConfigEntryNotReady("Account has not been setup")
    
    now = utcnow()
    account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT]
    account_info = account_result.account if account_result is not None else None
    for point in account_info["electricity_meter_points"]:
      # We only care about points that have active agreements
      electricity_tariff = get_active_tariff(now, point["agreements"])
      if electricity_tariff is not None:
        for meter in point["meters"]:
          mpan = point["mpan"]
          serial_number = meter["serial_number"]
          previous_consumption_coordinator_key = DATA_PREVIOUS_CONSUMPTION_COORDINATOR_KEY.format(mpan, serial_number)
          if previous_consumption_coordinator_key not in hass.data[DOMAIN][account_id]:
            raise ConfigEntryNotReady(f"Previous electricity consumption has not been setup for {mpan}/{serial_number}")
          
    for point in account_info["gas_meter_points"]:
      # We only care about points that have active agreements
      gas_tariff = get_active_tariff(now, point["agreements"])
      if gas_tariff is not None:
        for meter in point["meters"]:
          mprn = point["mprn"]
          serial_number = meter["serial_number"]
          previous_consumption_coordinator_key = DATA_PREVIOUS_CONSUMPTION_COORDINATOR_KEY.format(mprn, serial_number)
          if previous_consumption_coordinator_key not in hass.data[DOMAIN][account_id]:
            raise ConfigEntryNotReady(f"Previous gas consumption has not been setup for {mprn}/{serial_number}")

    await hass.config_entries.async_forward_entry_setups(entry, TARIFF_COMPARISON_PLATFORMS)
  
  entry.async_on_unload(entry.add_update_listener(options_update_listener))

  return True

def _async_get_device_by_identifier(
  device_registry: dr.DeviceRegistry,
  identifier: tuple[str, str],
  config_entry_id: str | None = None
) -> dr.DeviceEntry | None:
  """Retrieve a device by identifier with backward compatibility for older Home Assistant cores."""
  if hasattr(device_registry, "async_get_device_by_identifier") and config_entry_id is not None:
    return device_registry.async_get_device_by_identifier(identifier, config_entry_id)
  return device_registry.async_get_device(identifiers={identifier})

async def async_setup_dependencies(hass, config, entry_id: str | None = None):
  """Setup the coordinator and api client which will be shared by various entities"""
  account_id = config[CONFIG_ACCOUNT_ID]

  # Delete legacy issues
  ir.async_delete_issue(hass, DOMAIN, f"intelligent_manual_service_{account_id}")
  ir.async_delete_issue(hass, DOMAIN, REPAIR_UNIQUE_RATES_CHANGED_KEY.format(account_id))
  ir.async_delete_issue(hass, DOMAIN, REPAIR_ACCOUNT_NOT_FOUND.format(account_id))
  ir.async_delete_issue(hass, DOMAIN, REPAIR_INVALID_API_KEY.format(account_id))

  electricity_price_cap = None
  if (CONFIG_MAIN_PRICE_CAP_SETTINGS in config and CONFIG_MAIN_ELECTRICITY_PRICE_CAP in config[CONFIG_MAIN_PRICE_CAP_SETTINGS]):
    electricity_price_cap = config[CONFIG_MAIN_PRICE_CAP_SETTINGS][CONFIG_MAIN_ELECTRICITY_PRICE_CAP]

  gas_price_cap = None
  if (CONFIG_MAIN_PRICE_CAP_SETTINGS in config and CONFIG_MAIN_GAS_PRICE_CAP in config[CONFIG_MAIN_PRICE_CAP_SETTINGS]):
    gas_price_cap = config[CONFIG_MAIN_PRICE_CAP_SETTINGS][CONFIG_MAIN_GAS_PRICE_CAP]

  favour_direct_debit_rates = True
  if CONFIG_MAIN_FAVOUR_DIRECT_DEBIT_RATES in config:
    favour_direct_debit_rates = config[CONFIG_MAIN_FAVOUR_DIRECT_DEBIT_RATES]

  _LOGGER.info(f'electricity_price_cap: {electricity_price_cap}')
  _LOGGER.info(f'gas_price_cap: {gas_price_cap}')

  # Close any existing clients, as our new client may have changed
  await _async_close_client(hass, account_id)
  # Use a Home Assistant managed session rather than a private one. HA configures
  # and looks after the DNS resolver and connector; a private aiohttp session
  # inside HA was observed to wedge for days (every request hanging until the
  # timeout, on both API hosts, until the entry was reloaded).
  session = async_create_clientsession(
    hass,
    headers={ "user-agent": f'{user_agent_value}/{INTEGRATION_VERSION}' },
    skip_auto_headers=['User-Agent'],
    timeout=aiohttp.ClientTimeout(total=60, sock_connect=20, sock_read=20),
  )
  client = OctopusEnergyApiClient(config[CONFIG_MAIN_API_KEY], electricity_price_cap, gas_price_cap, favour_direct_debit_rates=favour_direct_debit_rates, session=session)
  hass.data[DOMAIN][account_id][DATA_CLIENT] = client

  if (CONFIG_MAIN_HOME_PRO_SETTINGS in config and
      CONFIG_MAIN_HOME_PRO_ADDRESS in config[CONFIG_MAIN_HOME_PRO_SETTINGS] and
      config[CONFIG_MAIN_HOME_PRO_SETTINGS][CONFIG_MAIN_HOME_PRO_ADDRESS] is not None):
    home_pro_client = OctopusEnergyHomeProApiClient(config[CONFIG_MAIN_HOME_PRO_SETTINGS][CONFIG_MAIN_HOME_PRO_ADDRESS], config[CONFIG_MAIN_HOME_PRO_SETTINGS][CONFIG_MAIN_HOME_PRO_API_KEY] if CONFIG_MAIN_HOME_PRO_API_KEY in config[CONFIG_MAIN_HOME_PRO_SETTINGS] else None)
    hass.data[DOMAIN][account_id][DATA_HOME_PRO_CLIENT] = home_pro_client
  
  # Delete any issues that may have been previously raised
  ir.async_delete_issue(hass, DOMAIN, safe_repair_key(REPAIR_UNIQUE_RATES_CHANGED_KEY, account_id))
  ir.async_delete_issue(hass, DOMAIN, safe_repair_key(REPAIR_ACCOUNT_NOT_FOUND, account_id))

  try:
    ir.async_delete_issue(hass, DOMAIN, safe_repair_key(REPAIR_INVALID_API_KEY, account_id))
    account_info = await client.async_get_account(config[CONFIG_ACCOUNT_ID])
    if (account_info is None):
      raise ConfigEntryNotReady(f"Failed to retrieve account information")
    await async_save_cached_account(hass, account_id, account_info)
  except Exception as e:
    if isinstance(e, ApiException) == False:
      raise

    if isinstance(e, AuthenticationException):
      ir.async_create_issue(
        hass,
        DOMAIN,
        safe_repair_key(REPAIR_INVALID_API_KEY, account_id),
        is_fixable=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key="invalid_api_key",
        translation_placeholders={ "account_id": account_id },
      )
      raise ConfigEntryNotReady(f"Failed to retrieve account information: {api_exception_to_string(e)}")
    else:
      account_info = await async_load_cached_account(hass, account_id)
      if (account_info is None):
        raise ConfigEntryNotReady(f"Failed to retrieve account information: {api_exception_to_string(e)}")
      else:
        _LOGGER.warning(f"Using cached account information for {account_id} during startup. This data will be updated automatically when available.")

  hass.data[DOMAIN][account_id][DATA_ACCOUNT] = AccountCoordinatorResult(utcnow(), 1, account_info)

  device_registry = dr.async_get(hass)
  now = utcnow()

  if account_info is not None and len(account_info["gas_meter_points"]) > 0:
    for point in account_info["gas_meter_points"]:
      mprn = point["mprn"]
      for meter in point["meters"]:
        serial_number = meter["serial_number"]

        tariff = get_active_tariff(now, point["agreements"])
        if tariff is None:
          gas_device = _async_get_device_by_identifier(device_registry, (DOMAIN, f"gas_{serial_number}_{mprn}"), entry_id)
          if gas_device is not None:
            _LOGGER.debug(f'Removed gas device {serial_number}/{mprn} due to no active tariff')
            device_registry.async_remove_device(gas_device.id)

        # Remove gas meter devices which had incorrect identifier
        gas_device = _async_get_device_by_identifier(device_registry, (DOMAIN, f"electricity_{serial_number}_{mprn}"), entry_id)
        if gas_device is not None:
          device_registry.async_remove_device(gas_device.id)

  account_debug_override = await async_get_account_debug_override(hass, account_id)
  for point in account_info["electricity_meter_points"]:
    mpan = point["mpan"]
    electricity_tariff = get_active_tariff(now, point["agreements"])

    for meter in point["meters"]:  
      serial_number = meter["serial_number"]
      
      if electricity_tariff is None:
        _LOGGER.debug(f'Removed electricity device {serial_number}/{mpan} due to no active tariff')
        electricity_device = _async_get_device_by_identifier(device_registry, (DOMAIN, f"electricity_{serial_number}_{mpan}"), entry_id)
        if electricity_device is not None:
          device_registry.async_remove_device(electricity_device.id)

  should_mock_intelligent_data = account_debug_override.mock_intelligent_controls if account_debug_override is not None else False
  if should_mock_intelligent_data:
    # Pick the first meter if we're mocking our intelligent data
    for point in account_info["electricity_meter_points"]:
      tariff = get_active_tariff(now, point["agreements"])
      if tariff is not None:
        for meter in point["meters"]:
          break

  await async_register_intelligent_devices(hass, config, now, account_id, should_mock_intelligent_data)
  await async_register_charge_pack_devices(hass, now, account_id, entry_id, account_debug_override.mock_charge_pack if account_debug_override is not None else False)

  for point in account_info["electricity_meter_points"]:
    # We only care about points that have active agreements
    electricity_tariff = get_active_tariff(now, point["agreements"])
    if electricity_tariff is not None:
      for meter in point["meters"]:
        mpan = point["mpan"]
        serial_number = meter["serial_number"]
        is_export_meter = meter["is_export"]
        is_smart_meter = meter["is_smart_meter"]
        override = await async_get_meter_debug_override(hass, mpan, serial_number)
        tariff_override = override.tariff if override is not None else None
        intelligent_rate_mode = (config[CONFIG_MAIN_INTELLIGENT_SETTINGS][CONFIG_MAIN_INTELLIGENT_RATE_MODE] 
                                 if CONFIG_MAIN_INTELLIGENT_SETTINGS in config and CONFIG_MAIN_INTELLIGENT_RATE_MODE in config[CONFIG_MAIN_INTELLIGENT_SETTINGS] 
                                 else CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES)
        
        minimum_dispatch_duration_in_minutes = (config[CONFIG_MAIN_INTELLIGENT_SETTINGS][CONFIG_MAIN_INTELLIGENT_MINIMUM_DISPATCH_DURATION_IN_MINUTES] 
                                 if CONFIG_MAIN_INTELLIGENT_SETTINGS in config and CONFIG_MAIN_INTELLIGENT_MINIMUM_DISPATCH_DURATION_IN_MINUTES in config[CONFIG_MAIN_INTELLIGENT_SETTINGS] 
                                 else CONFIG_DEFAULT_MINIMUM_DISPATCH_DURATION_IN_MINUTES)
        
        enforce_intelligent_cap = (config[CONFIG_MAIN_INTELLIGENT_SETTINGS][CONFIG_MAIN_INTELLIGENT_ENFORCE_CAP]
                                   if CONFIG_MAIN_INTELLIGENT_SETTINGS in config and CONFIG_MAIN_INTELLIGENT_ENFORCE_CAP in config[CONFIG_MAIN_INTELLIGENT_SETTINGS]
                                   else False)

        await async_setup_electricity_rates_coordinator(hass,
                                                        account_id,
                                                        mpan,
                                                        serial_number,
                                                        is_smart_meter,
                                                        is_export_meter,
                                                        intelligent_rate_mode,
                                                        tariff_override,
                                                        minimum_dispatch_duration_in_minutes,
                                                        enforce_intelligent_cap)

  mock_heat_pump = account_debug_override.mock_heat_pump if account_debug_override is not None else False
  if mock_heat_pump:
    _LOGGER.info("Mocking heat pump configuration and status")
    heat_pump_id = get_mock_heat_pump_id()
    await async_setup_heat_pump_coordinator(hass, account_id, heat_pump_id, True)

    key = DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_KEY.format(heat_pump_id)
    try:
      hass.data[DOMAIN][account_id][key] = HeatPumpCoordinatorResult(now, 1, heat_pump_id, mock_heat_pump_status_and_configuration())
      await async_save_cached_heat_pump(hass, account_id, heat_pump_id, hass.data[DOMAIN][account_id][key].data)
    except:
      _LOGGER.warning(f"Failed to retrieve mocked heat pump information for {account_id} during startup. Loading from cache.")
      hass.data[DOMAIN][account_id][key] = HeatPumpCoordinatorResult(now, 1, heat_pump_id, await async_load_cached_heat_pump(hass, account_id, heat_pump_id))
  elif "property_ids" in account_info:
    heat_pump_ids = []
    try:
      heat_pump_ids = await client.async_get_heat_pump_ids(account_id, account_info["property_ids"])
      await async_save_cached_heat_pump_ids(hass, account_id, heat_pump_ids)
    except:
      _LOGGER.warning(f"Failed to retrieve heat pump information for {account_id} during startup. Loading from cache.")
      heat_pump_ids = await async_load_cached_heat_pump_ids(hass, account_id)

    if heat_pump_ids is None:
      heat_pump_ids = []

    hass.data[DOMAIN][account_id][DATA_HEAT_PUMP_IDS] = heat_pump_ids
    for heat_pump_id in heat_pump_ids:
      await async_setup_heat_pump_coordinator(hass, account_id, heat_pump_id, False)

      key = DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_KEY.format(heat_pump_id)
      try:
        hass.data[DOMAIN][account_id][key] = HeatPumpCoordinatorResult(now, 1, heat_pump_id, await client.async_get_heat_pump_configuration_and_status(account_id, heat_pump_id))
        await async_save_cached_heat_pump(hass, account_id, heat_pump_id, hass.data[DOMAIN][account_id][key].data)
      except:
        hass.data[DOMAIN][account_id][key] = HeatPumpCoordinatorResult(now, 1, heat_pump_id, await async_load_cached_heat_pump(hass, account_id, heat_pump_id))

  await async_setup_account_info_coordinator(hass, account_id)

  await async_setup_power_up_down_coordinators(hass, account_id)

async def options_update_listener(hass, entry):
  """Handle options update."""
  await hass.config_entries.async_reload(entry.entry_id)

  if entry.data[CONFIG_KIND] == CONFIG_KIND_ACCOUNT:
    account_id = entry.data[CONFIG_ACCOUNT_ID]

    # If the main account has been reloaded, then reload all other entries to make sure they're referencing
    # the correct references (e.g. rate coordinators)
    child_entries = hass.config_entries.async_entries(DOMAIN, include_ignore=False)
    for child_entry in child_entries:
      child_entry_config = dict(child_entry.data)

      if child_entry_config[CONFIG_KIND] != CONFIG_KIND_ACCOUNT and child_entry_config[CONFIG_ACCOUNT_ID] == account_id:
        await hass.config_entries.async_reload(child_entry.entry_id)

async def async_unload_entry(hass, entry):
    """Unload a config entry."""

    unload_ok = False
    if entry.data[CONFIG_KIND] == CONFIG_KIND_ACCOUNT:
      unload_ok = await hass.config_entries.async_unload_platforms(entry, ACCOUNT_PLATFORMS)
      if unload_ok:
        account_id = entry.data[CONFIG_ACCOUNT_ID]
        await _async_close_client(hass, account_id)
        hass.data[DOMAIN].pop(account_id)

    elif entry.data[CONFIG_KIND] == CONFIG_KIND_TARIFF_COMPARISON:
      unload_ok = await hass.config_entries.async_unload_platforms(entry, TARIFF_COMPARISON_PLATFORMS)
    
    elif entry.data[CONFIG_KIND] == CONFIG_KIND_COST_TRACKER:
      unload_ok = await hass.config_entries.async_unload_platforms(entry, COST_TRACKER_PLATFORMS)

    return unload_ok

def setup(hass, config):
  """Set up is called when Home Assistant is loading our component."""

  def purge_invalid_external_statistic_ids(call):
    """Handle the service call."""

    account_id = None
    for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False):
      if CONFIG_KIND in entry.data and entry.data[CONFIG_KIND] == CONFIG_KIND_ACCOUNT:
        account_id = entry.data[CONFIG_ACCOUNT_ID]

    if account_id is None:
      raise Exception("Failed to find account id")
      
    account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT]
    account_info = account_result.account if account_result is not None else None
    
    external_statistic_ids_to_remove = get_statistic_ids_to_remove(utcnow(), account_info)

    if len(external_statistic_ids_to_remove) > 0:
      get_instance(hass).async_clear_statistics(external_statistic_ids_to_remove)
      _LOGGER.debug(f'Removing the following external statistics: {external_statistic_ids_to_remove}')

  hass.services.register(DOMAIN, "purge_invalid_external_statistic_ids", purge_invalid_external_statistic_ids)

  async def clear_all_cache_files(call):
    """Handle the service call."""
    cleared_files = await hass.async_add_executor_job(clear_cache_files, hass)
    _LOGGER.debug(f"Cleared the following cache files: {cleared_files}")

  hass.services.register(DOMAIN, "clear_all_cache_files", clear_all_cache_files)

  last_graphql_query_at: datetime | None = None

  async def run_graphql_query(call):
    """Handle the service call."""
    nonlocal last_graphql_query_at

    current = utcnow()
    if last_graphql_query_at is not None and (last_graphql_query_at + RUN_GRAPHQL_QUERY_MINIMUM_INTERVAL) > current:
      raise ServiceValidationError(f"This service can only be called once every minute. Please try again after {as_local((last_graphql_query_at + RUN_GRAPHQL_QUERY_MINIMUM_INTERVAL)).isoformat()}")

    account_id = call.data[CONFIG_ACCOUNT_ID]
    if DOMAIN not in hass.data or account_id not in hass.data[DOMAIN] or DATA_CLIENT not in hass.data[DOMAIN][account_id]:
      raise ServiceValidationError(f"Could not find an account with the id '{account_id}'")

    last_graphql_query_at = current

    client = hass.data[DOMAIN][account_id][DATA_CLIENT]
    return await client.async_run_graphql_query(call.data["query"], call.data.get("variables"), call.data["target"])

  hass.services.register(
    DOMAIN,
    "run_graphql_query",
    run_graphql_query,
    schema=vol.Schema({
      vol.Required(CONFIG_ACCOUNT_ID): cv.string,
      vol.Required("query"): cv.string,
      vol.Optional("variables"): dict,
      vol.Optional("target", default="octopus"): vol.In(["octopus", "kraken"]),
    }),
    supports_response=SupportsResponse.ONLY
  )

  # Return boolean to indicate that initialization was successful.
  return True

async def async_register_charge_pack_devices(hass, now: datetime, account_id: str, entry_id: str | None, should_mock_charge_pack: bool):
  """Home batteries Octopus controls (Charge Pack, e.g. a SmartFlex device of type INVERTERS):
  each gets a device with calendars of its planned charges and discharges, and sensors.
  should_mock_charge_pack: the account debug override mock_charge_pack (a mock battery and plan)."""
  client: OctopusEnergyApiClient = hass.data[DOMAIN][account_id][DATA_CLIENT]
  if should_mock_charge_pack:
    _LOGGER.info("Mocking a charge pack device")
    devices = [get_mock_charge_pack_device()]
  else:
    try:
      devices = await client.async_get_charge_pack_devices(account_id)
      await async_save_cached_charge_pack_devices(hass, account_id, devices)
      _async_remove_old_charge_pack_devices(hass, entry_id, devices)
    except Exception as e:
      if isinstance(e, ApiException) == False:
        raise
      devices = await async_load_cached_charge_pack_devices(hass, account_id)
      if len(devices) > 0:
        _LOGGER.warning(f"Using cached charge pack device information for {account_id} during startup. This data will be updated automatically when available.")

  hass.data[DOMAIN][account_id][DATA_CHARGE_PACK_DEVICES] = devices
  for device in devices:
    _LOGGER.debug(f"Found a charge pack device for {account_id}: {device.name} ({device.device_type}, {device.provider}, {device.status})")
    history = await async_load_cached_charge_pack_history(hass, device.id)
    # Read the plan straight away (an hour ago: due), keeping the history
    hass.data[DOMAIN][account_id][DATA_CHARGE_PACK_DISPATCHES.format(device.id)] = ChargePackDispatchesCoordinatorResult(
      now - timedelta(hours=1), 1, [], history
    )
    await async_setup_charge_pack_coordinator(hass, account_id, device.id, should_mock_charge_pack)

def _async_remove_old_charge_pack_devices(hass, entry_id: str | None, devices: list):
  """Remove the charge pack devices (and so their entities) that are no longer on the account. Only
  called with the devices Octopus has just sent, not the cached or mock ones."""
  if entry_id is None:
    return

  device_registry = dr.async_get(hass)
  current = set(f"charge_pack_{device.id}" for device in devices)
  for registered in dr.async_entries_for_config_entry(device_registry, entry_id):
    for domain, identifier in registered.identifiers:
      if domain == DOMAIN and identifier.startswith("charge_pack_") and identifier not in current:
        _LOGGER.debug(f"Removed charge pack device {identifier} as it's no longer on the account")
        device_registry.async_remove_device(registered.id)
        break

async def async_register_intelligent_devices(hass, config: dict, now: datetime, account_id: str, should_mock_intelligent_data: bool):
  intelligent_manual_service_enabled = True
  intelligent_devices = []
  client: OctopusEnergyApiClient = hass.data[DOMAIN][account_id][DATA_CLIENT]

  if should_mock_intelligent_data:
    # Load from cache to make sure everything works as intended
    intelligent_devices = await async_load_cached_intelligent_devices(hass, account_id)
    if intelligent_devices is None or len(intelligent_devices) < 1:
      intelligent_devices = mock_intelligent_devices()
  else:
    try:
      intelligent_devices = await client.async_get_intelligent_devices(account_id)
    except Exception as e:
      if isinstance(e, ApiException) == False:
        raise

      intelligent_devices = await async_load_cached_intelligent_devices(hass, account_id)
      if (intelligent_devices is not None):
        _LOGGER.warning(f"Using cached intelligent device information for {account_id} during startup. This data will be updated automatically when available.")

  hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DEVICES] = IntelligentDeviceCoordinatorResult(now, 1, intelligent_devices)
  hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES] = dict()

  if (CONFIG_MAIN_INTELLIGENT_SETTINGS not in config or
      CONFIG_MAIN_INTELLIGENT_MANUAL_DISPATCHES not in config[CONFIG_MAIN_INTELLIGENT_SETTINGS] or
      config[CONFIG_MAIN_INTELLIGENT_SETTINGS][CONFIG_MAIN_INTELLIGENT_MANUAL_DISPATCHES] == False):
    intelligent_manual_service_enabled = False

  await async_save_cached_intelligent_devices(hass, account_id, intelligent_devices)

  for intelligent_device in intelligent_devices:
    cached_dispatches = await async_load_cached_intelligent_dispatches(hass, account_id, intelligent_device.id)
    intelligent_dispatches_history = await async_load_cached_intelligent_dispatches_history(hass, intelligent_device.id)
    
    if cached_dispatches is not None:
      hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES][intelligent_device.id] = IntelligentDispatchesCoordinatorResult(
        now - timedelta(hours=1),
        1,
        cached_dispatches,
        intelligent_dispatches_history,
        0,
        now - timedelta(hours=1)
      )
    else:
      hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES][intelligent_device.id] = None

    intelligent_features = get_intelligent_features(intelligent_device.provider)  if intelligent_device is not None else None
    if intelligent_features is not None:
      # Delete legacy issue
      ir.async_delete_issue(hass, DOMAIN, REPAIR_UNKNOWN_INTELLIGENT_PROVIDER.format(intelligent_device.provider))
      if intelligent_features.is_default_features == True:
        ir.async_create_issue(
          hass,
          DOMAIN,
          REPAIR_UNKNOWN_INTELLIGENT_PROVIDER.format(intelligent_device.provider),
          is_fixable=False,
          severity=ir.IssueSeverity.WARNING,
          learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/repairs/unknown_intelligent_provider",
          translation_key="unknown_intelligent_provider",
          translation_placeholders={ "account_id": account_id, "provider": intelligent_device.provider },
        )

      intelligent_repair_key = safe_repair_key("intelligent_manual_service_{}", account_id)
      if intelligent_features.planned_dispatches_supported and intelligent_manual_service_enabled == False:
        ir.async_create_issue(
          hass,
          DOMAIN,
          intelligent_repair_key,
          is_fixable=False,
          severity=ir.IssueSeverity.WARNING,
          learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/setup/account/#manually-refresh-intelligent-dispatches",
          translation_key="intelligent_manual_service",
          translation_placeholders={ "account_id": account_id, "polling_time": REFRESH_RATE_IN_MINUTES_INTELLIGENT },
        )
      else:
        ir.async_delete_issue(hass, DOMAIN, intelligent_repair_key)

        # Need to set initial data otherwise our rates won't update properly until an initial result has been requested
        if hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES][intelligent_device.id] is None:
          hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES][intelligent_device.id] = IntelligentDispatchesCoordinatorResult(
            now - timedelta(hours=1),
            1,
            IntelligentDispatches(None, [], []),
            IntelligentDispatchesHistory([]),
            0,
            now - timedelta(hours=1)
          )

    await async_setup_intelligent_dispatches_coordinator(
      hass,
      account_id,
      intelligent_device.id,
      should_mock_intelligent_data,
      intelligent_manual_service_enabled,
      intelligent_features.planned_dispatches_supported if intelligent_features is not None else True
    )

    await async_setup_intelligent_settings_coordinator(hass, account_id, intelligent_device.id, should_mock_intelligent_data)
    
    await async_setup_intelligent_devices_coordinator(hass, account_id, intelligent_devices, should_mock_intelligent_data)
