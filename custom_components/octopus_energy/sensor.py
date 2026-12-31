from datetime import timedelta
import voluptuous as vol
import logging

from homeassistant.util.dt import utcnow, now
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.helpers import entity_platform, issue_registry as ir, entity_registry as er, device_registry as dr
import homeassistant.helpers.config_validation as cv

from .electricity.current_consumption import OctopusEnergyCurrentElectricityConsumption
from .electricity.current_accumulative_consumption import OctopusEnergyCurrentAccumulativeElectricityConsumption
from .electricity.current_accumulative_cost import OctopusEnergyCurrentAccumulativeElectricityCost
from .electricity.current_demand import OctopusEnergyCurrentElectricityDemand
from .electricity.current_rate import OctopusEnergyElectricityCurrentRate
from .electricity.next_rate import OctopusEnergyElectricityNextRate
from .electricity.previous_accumulative_consumption import OctopusEnergyPreviousAccumulativeElectricityConsumption
from .electricity.previous_accumulative_cost import OctopusEnergyPreviousAccumulativeElectricityCost
from .electricity.previous_rate import OctopusEnergyElectricityPreviousRate
from .electricity.standing_charge import OctopusEnergyElectricityCurrentStandingCharge
from .electricity.current_interval_accumulative_consumption_ import (
  OctopusEnergyCurrentElectricityIntervalAccumulativeConsumption,
)
from .electricity.previous_accumulative_cost_override import OctopusEnergyPreviousAccumulativeElectricityCostOverride
from .electricity.current_total_consumption import OctopusEnergyCurrentTotalElectricityConsumption
from .diagnostics_entities.heat_pump_data_last_retrieved import OctopusEnergyHeatPumpDataLastRetrieved
from .electricity.current_total_export import OctopusEnergyCurrentTotalElectricityExport
from .gas.current_rate import OctopusEnergyGasCurrentRate
from .gas.next_rate import OctopusEnergyGasNextRate
from .gas.previous_rate import OctopusEnergyGasPreviousRate
from .gas.previous_accumulative_consumption_cubic_meters import (
  OctopusEnergyPreviousAccumulativeGasConsumptionCubicMeters,
)
from .gas.previous_accumulative_consumption_kwh import OctopusEnergyPreviousAccumulativeGasConsumptionKwh
from .gas.previous_accumulative_cost import OctopusEnergyPreviousAccumulativeGasCost
from .gas.current_consumption import OctopusEnergyCurrentGasConsumption
from .gas.current_accumulative_consumption_kwh import OctopusEnergyCurrentAccumulativeGasConsumptionKwh
from .gas.current_accumulative_consumption_cubic_meters import OctopusEnergyCurrentAccumulativeGasConsumptionCubicMeters
from .gas.current_accumulative_cost import OctopusEnergyCurrentAccumulativeGasCost
from .gas.standing_charge import OctopusEnergyGasCurrentStandingCharge
from .gas.previous_accumulative_cost_override import OctopusEnergyPreviousAccumulativeGasCostOverride
from .gas.current_total_consumption_cubic_meters import OctopusEnergyCurrentTotalGasConsumptionCubicMeters
from .gas.current_total_consumption_kwh import OctopusEnergyCurrentTotalGasConsumptionKwh
from .wheel_of_fortune.electricity_spins import OctopusEnergyWheelOfFortuneElectricitySpins
from .wheel_of_fortune.gas_spins import OctopusEnergyWheelOfFortuneGasSpins
from .cost_tracker.cost_tracker import OctopusEnergyCostTrackerSensor
from .cost_tracker.cost_tracker_week import OctopusEnergyCostTrackerWeekSensor
from .cost_tracker.cost_tracker_month import OctopusEnergyCostTrackerMonthSensor
from .octoplus.free_electricity_session_baseline import OctopusEnergyFreeElectricitySessionBaseline
from .octoplus.power_up_baseline import OctopusEnergyPowerUpBaseline
from .octoplus.power_down_baseline import OctopusEnergyPowerDownBaseline
from .octoplus.weekend_happy_hours import OctopusEnergyOctoplusWeekendHappyHours
from .octoplus.weekend_happy_hour_tokens import OctopusEnergyOctoplusWeekendHappyHourTokens
from .diagnostics_entities.account_data_last_retrieved import OctopusEnergyAccountDataLastRetrieved
from .diagnostics_entities.electricity_current_consumption_home_pro_data_last_retrieved import (
  OctopusEnergyElectricityCurrentConsumptionHomeProDataLastRetrieved,
)
from .diagnostics_entities.gas_current_consumption_data_last_retrieved import (
  OctopusEnergyGasCurrentConsumptionDataLastRetrieved,
)
from .diagnostics_entities.electricity_rates_data_last_retrieved import (
  OctopusEnergyElectricityCurrentRatesDataLastRetrieved,
)
from .diagnostics_entities.electricity_previous_consumption_and_rates_data_last_retrieved import (
  OctopusEnergyElectricityPreviousConsumptionAndRatesDataLastRetrieved,
)
from .diagnostics_entities.electricity_standing_charge_data_last_retrieved import (
  OctopusEnergyElectricityCurrentStandingChargeDataLastRetrieved,
)
from .diagnostics_entities.saving_sessions_data_last_retrieved import OctopusEnergySavingSessionsDataLastRetrieved
from .diagnostics_entities.wheel_of_fortune_data_last_retrieved import OctopusEnergyWheelOfFortuneDataLastRetrieved
from .diagnostics_entities.intelligent_dispatches_data_last_retrieved import (
  OctopusEnergyIntelligentDispatchesDataLastRetrieved,
)
from .diagnostics_entities.intelligent_settings_data_last_retrieved import (
  OctopusEnergyIntelligentSettingsDataLastRetrieved,
)
from .diagnostics_entities.free_electricity_sessions_data_last_retrieved import (
  OctopusEnergyFreeElectricitySessionsDataLastRetrieved,
)
from .diagnostics_entities.electricity_current_consumption_data_last_retrieved import (
  OctopusEnergyElectricityCurrentConsumptionDataLastRetrieved,
)
from .diagnostics_entities.gas_current_consumption_home_pro_data_last_retrieved import (
  OctopusEnergyGasCurrentConsumptionHomeProDataLastRetrieved,
)
from .diagnostics_entities.gas_previous_consumption_and_rates_data_last_retrieved import (
  OctopusEnergyGasPreviousConsumptionAndRatesDataLastRetrieved,
)
from .diagnostics_entities.gas_rates_data_last_retrieved import OctopusEnergyGasCurrentRatesDataLastRetrieved
from .diagnostics_entities.gas_standing_charge_data_last_retrieved import (
  OctopusEnergyGasCurrentStandingChargeDataLastRetrieved,
)
from .diagnostics_entities.power_down_data_last_retrieved import OctopusEnergyPowerDownDataLastRetrieved
from .diagnostics_entities.power_up_data_last_retrieved import OctopusEnergyPowerUpDataLastRetrieved
from .heat_pump import get_mock_heat_pump_id
from .heat_pump.sensor_temperature import OctopusEnergyHeatPumpSensorTemperature
from .heat_pump.sensor_humidity import OctopusEnergyHeatPumpSensorHumidity
from .heat_pump.lifetime_scop import OctopusEnergyHeatPumpLifetimeSCoP
from .heat_pump.lifetime_heat_output import OctopusEnergyHeatPumpLifetimeHeatOutput
from .heat_pump.lifetime_energy_input import OctopusEnergyHeatPumpLifetimeEnergyInput
from .heat_pump.fixed_target_flow_temperature import OctopusEnergyHeatPumpFixedTargetFlowTemperature
from .heat_pump.weather_compensation_minimum_temperature import (
  OctopusEnergyHeatPumpWeatherCompensationMinimumTemperature,
)
from .heat_pump.weather_compensation_maximum_temperature import (
  OctopusEnergyHeatPumpWeatherCompensationMaximumTemperature,
)
from .heat_pump.sensor_battery import OctopusEnergyHeatPumpSensorBattery
from .heat_pump.live_outdoor_temperature import OctopusEnergyHeatPumpLiveOutdoorTemperature
from .heat_pump.live_cop import OctopusEnergyHeatPumpLiveCoP
from .heat_pump.live_heat_output import OctopusEnergyHeatPumpLiveHeatOutput
from .heat_pump.live_power_input import OctopusEnergyHeatPumpLivePowerInput
from .api_client.intelligent_device import IntelligentDevice
from .intelligent.current_state import OctopusEnergyIntelligentCurrentState
from .intelligent.state_of_charge import OctopusEnergyIntelligentStateOfCharge
from .intelligent import get_intelligent_features
from .intelligent.charge_cap_hours import OctopusEnergyIntelligentChargeCapHours

from .utils.debug_overrides import async_get_account_debug_override, async_get_meter_debug_override

from .coordinators.current_consumption import async_create_current_consumption_coordinator
from .coordinators.gas_rates import async_setup_gas_rates_coordinator
from .coordinators.previous_consumption_and_rates import async_create_previous_consumption_and_rates_coordinator
from .coordinators.electricity_standing_charges import async_setup_electricity_standing_charges_coordinator
from .coordinators.gas_standing_charges import async_setup_gas_standing_charges_coordinator
from .coordinators.wheel_of_fortune import async_setup_wheel_of_fortune_spins_coordinator
from .coordinators.current_consumption_home_pro import async_create_home_pro_current_consumption_coordinator
from .coordinators.intelligent_device import IntelligentDeviceCoordinatorResult

from .api_client.heat_pump import HeatPumpResponse
from .api_client.intelligent_device import IntelligentDevice

from .api_client import OctopusEnergyApiClient
from .utils.tariff_cache import async_get_cached_tariff_total_unique_rates, async_save_cached_tariff_total_unique_rates
from .utils.rate_information import get_peak_type, get_unique_rates, has_peak_rates

from .account.balance import OctopusEnergyAccountBalance
from .diagnostics_entities.account_balance_data_last_retrieved import OctopusEnergyAccountBalanceDataLastRetrieved
from .coordinators.account_balance import async_setup_account_balance_coordinator
from .octoplus.points import OctopusEnergyOctoplusPoints
from .octoplus.saving_session_baseline import OctopusEnergySavingSessionBaseline

from .utils import Tariff, get_active_tariff
from .utils.repairs import safe_repair_key
from .const import (
  CONFIG_COST_TRACKER_MPAN,
  CONFIG_ACCOUNT_ID,
  CONFIG_COST_TRACKER_TARGET_ENTITY_ID,
  CONFIG_DEFAULT_LIVE_ELECTRICITY_CONSUMPTION_REFRESH_IN_MINUTES,
  CONFIG_DEFAULT_LIVE_GAS_CONSUMPTION_REFRESH_IN_MINUTES,
  CONFIG_KIND,
  CONFIG_KIND_ACCOUNT,
  CONFIG_KIND_COST_TRACKER,
  CONFIG_KIND_TARIFF_COMPARISON,
  CONFIG_MAIN_HOME_MINI_SETTINGS,
  CONFIG_MAIN_INTELLIGENT_RATE_MODE,
  CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES,
  CONFIG_MAIN_INTELLIGENT_SETTINGS,
  CONFIG_MAIN_LEGACY_SAVING_SESSIONS_FREE_ELECTRICITY_PRESENT,
  CONFIG_MAIN_LIVE_ELECTRICITY_CONSUMPTION_REFRESH_IN_MINUTES,
  CONFIG_MAIN_LIVE_GAS_CONSUMPTION_REFRESH_IN_MINUTES,
  CONFIG_MAIN_PRICE_CAP_SETTINGS,
  CONFIG_TARIFF_COMPARISON_MPAN_MPRN,
  DATA_ACCOUNT_COORDINATOR,
  DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_COORDINATOR,
  DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_KEY,
  DATA_HEAT_PUMP_IDS,
  DATA_HOME_PRO_CLIENT,
  DATA_INTELLIGENT_DEVICES,
  DATA_INTELLIGENT_DISPATCHES_COORDINATOR,
  DATA_INTELLIGENT_SETTINGS_COORDINATOR,
  DATA_PREVIOUS_CONSUMPTION_COORDINATOR_KEY,
  DATA_POWER_UP_DOWN_COORDINATOR,
  DEFAULT_CALORIFIC_VALUE,
  DOMAIN,
  CONFIG_MAIN_SUPPORTS_LIVE_CONSUMPTION,
  CONFIG_MAIN_CALORIFIC_VALUE,
  CONFIG_MAIN_ELECTRICITY_PRICE_CAP,
  CONFIG_MAIN_GAS_PRICE_CAP,
  DATA_ELECTRICITY_RATES_COORDINATOR_KEY,
  DATA_CLIENT,
  DATA_ACCOUNT,
  REPAIR_FREE_ELECTRICITY_SENSORS_REMOVAL,
  REPAIR_WEEKEND_HAPPY_HOURS_SENSOR_DEPRECATED,
)

_LOGGER = logging.getLogger(__name__)


async def get_unique_electricity_rates(hass, client: OctopusEnergyApiClient, tariff: Tariff):
  total_unique_rates = await async_get_cached_tariff_total_unique_rates(hass, tariff.code)
  if total_unique_rates is None:
    _LOGGER.info(f"Retrieving electricity rates '{tariff.code}' to determine number of unique rates")

    current_date = now()
    # Look at yesterdays rates so we have a complete picture
    period_from = current_date.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    period_to = period_from + timedelta(days=1)
    rates = await client.async_get_electricity_rates(tariff.product, tariff.code, True, period_from, period_to)
    if rates is None:
      _LOGGER.warning(
        f"Failed to retrieve rates for tariff '{tariff.product}/{tariff.code}' to determine unique rates. Defaulting to single unique rate."
      )
      return 1

    total_unique_rates = len(get_unique_rates(current_date - timedelta(days=1), rates))
    if total_unique_rates < 1:
      _LOGGER.warning(
        f"No rates found for tariff '{tariff.product}/{tariff.code}' to determine unique rates. Defaulting to single unique rate."
      )
      return 1

    await async_save_cached_tariff_total_unique_rates(hass, tariff.code, total_unique_rates)

  return total_unique_rates


async def async_setup_entry(hass, entry, async_add_entities):
  """Setup sensors based on our entry"""

  config = dict(entry.data)

  if config[CONFIG_KIND] == CONFIG_KIND_ACCOUNT:
    await async_setup_default_sensors(hass, config, async_add_entities)

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
      "refresh_previous_consumption_data",
      vol.All(
        cv.make_entity_service_schema(
          {
            vol.Optional("start_time"): str,
          },
          extra=vol.ALLOW_EXTRA,
        ),
      ),
      "async_refresh_previous_consumption_data",
    )

    platform.async_register_entity_service(
      "spin_wheel_of_fortune",
      vol.All(
        cv.make_entity_service_schema(
          {},
          extra=vol.ALLOW_EXTRA,
        ),
      ),
      "async_spin_wheel",
      supports_response=SupportsResponse.OPTIONAL,
    )

    account_id = config[CONFIG_ACCOUNT_ID]
    account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT]
    account_info = account_result.account if account_result is not None else None
    if account_info is not None and account_info["octoplus_enrolled"] == True:
      platform.async_register_entity_service(
        "redeem_octoplus_points_into_account_credit",
        vol.All(
          cv.make_entity_service_schema(
            {
              vol.Required("points_to_redeem"): cv.positive_int,
            },
            extra=vol.ALLOW_EXTRA,
          ),
        ),
        "async_redeem_points_into_account_credit",
        # supports_response=SupportsResponse.OPTIONAL
      )
  elif config[CONFIG_KIND] == CONFIG_KIND_COST_TRACKER:
    await async_setup_cost_sensors(hass, entry, config, async_add_entities)

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
      "update_cost_tracker",
      vol.All(
        cv.make_entity_service_schema(
          {
            vol.Required("is_tracking_enabled"): bool,
          },
          extra=vol.ALLOW_EXTRA,
        ),
      ),
      "async_update_cost_tracker_config",
    )

    platform.async_register_entity_service(
      "reset_cost_tracker",
      vol.All(
        cv.make_entity_service_schema(
          {},
          extra=vol.ALLOW_EXTRA,
        ),
      ),
      "async_reset_cost_tracker",
    )

    platform.async_register_entity_service(
      "adjust_accumulative_cost_tracker",
      vol.All(
        cv.make_entity_service_schema(
          {
            vol.Required("date"): cv.date,
            vol.Required("consumption"): cv.positive_float,
            vol.Required("cost"): cv.positive_float,
          },
          extra=vol.ALLOW_EXTRA,
        ),
      ),
      "async_adjust_accumulative_cost_tracker",
    )

    platform.async_register_entity_service(
      "adjust_cost_tracker",
      vol.All(
        cv.make_entity_service_schema(
          {
            vol.Required("datetime"): cv.datetime,
            vol.Required("consumption"): cv.positive_float,
          },
          extra=vol.ALLOW_EXTRA,
        ),
      ),
      "async_adjust_cost_tracker",
    )

  elif config[CONFIG_KIND] == CONFIG_KIND_TARIFF_COMPARISON:
    await async_setup_tariff_comparison_sensors(hass, entry, config, async_add_entities)


def setup_wheel_of_fortune_sensors(hass: HomeAssistant, coordinator, client, account_id: str, account_info):
  """Create the Wheel of Fortune spin sensors for the supplies present on the account"""
  entities = []
  if account_info is None or len(account_info["electricity_meter_points"]) > 0:
    entities.append(OctopusEnergyWheelOfFortuneElectricitySpins(hass, coordinator, client, account_id))

  if account_info is None or len(account_info["gas_meter_points"]) > 0:
    entities.append(OctopusEnergyWheelOfFortuneGasSpins(hass, coordinator, client, account_id))

  return entities


async def async_setup_default_sensors(hass: HomeAssistant, config, async_add_entities):
  account_id = config[CONFIG_ACCOUNT_ID]
  legacy_saving_sessions_free_electricity_present = (
    config[CONFIG_MAIN_LEGACY_SAVING_SESSIONS_FREE_ELECTRICITY_PRESENT]
    if CONFIG_MAIN_LEGACY_SAVING_SESSIONS_FREE_ELECTRICITY_PRESENT in config
    else False
  )

  client = hass.data[DOMAIN][account_id][DATA_CLIENT]

  power_up_down_coordinator = hass.data[DOMAIN][account_id][DATA_POWER_UP_DOWN_COORDINATOR]
  home_pro_client = (
    hass.data[DOMAIN][account_id][DATA_HOME_PRO_CLIENT]
    if DATA_HOME_PRO_CLIENT in hass.data[DOMAIN][account_id]
    else None
  )

  account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT]
  account_info = account_result.account if account_result is not None else None
  if account_info is None:
    _LOGGER.error(f"Account information is not available for {account_id}")
    return

  wheel_of_fortune_coordinator = await async_setup_wheel_of_fortune_spins_coordinator(hass, account_id)

  entities = [
    OctopusEnergyAccountDataLastRetrieved(hass, hass.data[DOMAIN][account_id][DATA_ACCOUNT_COORDINATOR], account_id),
    *setup_wheel_of_fortune_sensors(hass, wheel_of_fortune_coordinator, client, account_id, account_info),
    OctopusEnergyPowerDownDataLastRetrieved(hass, power_up_down_coordinator, account_id),
    OctopusEnergyWheelOfFortuneDataLastRetrieved(hass, wheel_of_fortune_coordinator, account_id),
  ]

  if legacy_saving_sessions_free_electricity_present:
    entities.append(OctopusEnergySavingSessionsDataLastRetrieved(hass, power_up_down_coordinator, account_id))

  intelligent_result: IntelligentDeviceCoordinatorResult | None = (
    hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DEVICES]
    if DATA_INTELLIGENT_DEVICES in hass.data[DOMAIN][account_id]
    else None
  )
  intelligent_devices: list[IntelligentDevice] = intelligent_result.devices if intelligent_result is not None else []

  for intelligent_device in intelligent_devices:
    intelligent_dispatches_coordinator = (
      hass.data[DOMAIN][account_id][DATA_INTELLIGENT_DISPATCHES_COORDINATOR.format(intelligent_device.id)]
      if DATA_INTELLIGENT_DISPATCHES_COORDINATOR.format(intelligent_device.id) in hass.data[DOMAIN][account_id]
      else None
    )
    if intelligent_dispatches_coordinator is not None:
      entities.append(
        OctopusEnergyIntelligentDispatchesDataLastRetrieved(
          hass, intelligent_dispatches_coordinator, account_id, intelligent_device
        )
      )

      intelligent_features = get_intelligent_features(intelligent_device.provider)
      if intelligent_features.current_state_supported:
        entities.append(
          OctopusEnergyIntelligentCurrentState(hass, intelligent_dispatches_coordinator, intelligent_device, account_id)
        )

      if intelligent_features.planned_dispatches_supported:
        entities.append(
          OctopusEnergyIntelligentChargeCapHours(
            hass, intelligent_dispatches_coordinator, intelligent_device, account_id
          )
        )

      entities.append(
        OctopusEnergyIntelligentStateOfCharge(hass, intelligent_dispatches_coordinator, intelligent_device, account_id)
      )

    intelligent_settings_coordinator = (
      hass.data[DOMAIN][account_id][DATA_INTELLIGENT_SETTINGS_COORDINATOR.format(intelligent_device.id)]
      if DATA_INTELLIGENT_SETTINGS_COORDINATOR.format(intelligent_device.id) in hass.data[DOMAIN][account_id]
      else None
    )
    if intelligent_settings_coordinator is not None:
      entities.append(
        OctopusEnergyIntelligentSettingsDataLastRetrieved(
          hass, intelligent_settings_coordinator, account_id, intelligent_device
        )
      )

  registry = er.async_get(hass)
  entity_ids_to_migrate = []

  octoplus_enrolled = account_info is not None and account_info["octoplus_enrolled"] == True

  if legacy_saving_sessions_free_electricity_present:
    ir.async_create_issue(
      hass,
      DOMAIN,
      REPAIR_FREE_ELECTRICITY_SENSORS_REMOVAL,
      is_fixable=False,
      severity=ir.IssueSeverity.ERROR,
      learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions",
      translation_key="free_electricity_sensors_removal",
    )

  if octoplus_enrolled:
    entities.append(OctopusEnergyOctoplusPoints(hass, client, account_id))
    entities.append(OctopusEnergyOctoplusWeekendHappyHourTokens(hass, power_up_down_coordinator, account_id))

    # Deprecated in favour of the token balance sensor, so only provided to accounts that already have it
    weekend_happy_hours_repair_key = REPAIR_WEEKEND_HAPPY_HOURS_SENSOR_DEPRECATED.format(account_id)
    if (
      registry.async_get_entity_id("sensor", DOMAIN, f"octopus_energy_{account_id}_octoplus_weekend_happy_hours")
      is not None
    ):
      entities.append(OctopusEnergyOctoplusWeekendHappyHours(hass, power_up_down_coordinator, account_id))
      ir.async_create_issue(
        hass,
        DOMAIN,
        weekend_happy_hours_repair_key,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/architecture_decision_records/0005_weekend_happy_hours_token_balance",
        translation_key="weekend_happy_hours_sensor_deprecated",
        translation_placeholders={"account_id": account_id},
      )
    else:
      ir.async_delete_issue(hass, DOMAIN, weekend_happy_hours_repair_key)

    if legacy_saving_sessions_free_electricity_present:
      entities.append(
        OctopusEnergyFreeElectricitySessionsDataLastRetrieved(hass, power_up_down_coordinator, account_id)
      )

    entities.append(OctopusEnergyPowerUpDataLastRetrieved(hass, power_up_down_coordinator, account_id))

  account_debug_override = await async_get_account_debug_override(hass, account_id)

  now = utcnow()

  account_balance_coordinator = await async_setup_account_balance_coordinator(hass, account_id)
  entities.append(OctopusEnergyAccountBalance(hass, account_balance_coordinator, account_id))
  entities.append(OctopusEnergyAccountBalanceDataLastRetrieved(hass, account_balance_coordinator, account_id))

  if len(account_info["electricity_meter_points"]) > 0:
    electricity_price_cap = None
    if (
      CONFIG_MAIN_PRICE_CAP_SETTINGS in config
      and CONFIG_MAIN_ELECTRICITY_PRICE_CAP in config[CONFIG_MAIN_PRICE_CAP_SETTINGS]
    ):
      electricity_price_cap = config[CONFIG_MAIN_PRICE_CAP_SETTINGS][CONFIG_MAIN_ELECTRICITY_PRICE_CAP]

    for point in account_info["electricity_meter_points"]:
      # We only care about points that have active agreements
      electricity_tariff = get_active_tariff(now, point["agreements"])
      if electricity_tariff is not None:
        for meter in point["meters"]:
          mpan = point["mpan"]
          serial_number = meter["serial_number"]

          # Delete legacy issues
          ir.async_delete_issue(hass, DOMAIN, f"octopus_mini_not_valid_electricity_{mpan}_{serial_number}")

          _LOGGER.info(f"Adding electricity meter; mpan: {mpan}; serial number: {serial_number}")

          electricity_rate_coordinator = hass.data[DOMAIN][account_id][
            DATA_ELECTRICITY_RATES_COORDINATOR_KEY.format(mpan, serial_number)
          ]
          electricity_standing_charges_coordinator = await async_setup_electricity_standing_charges_coordinator(
            hass, account_id, mpan, serial_number
          )

          entities.append(
            OctopusEnergyElectricityCurrentRate(
              hass, electricity_rate_coordinator, meter, point, electricity_price_cap, account_id
            )
          )
          entities.append(OctopusEnergyElectricityPreviousRate(hass, electricity_rate_coordinator, meter, point))
          entities.append(OctopusEnergyElectricityNextRate(hass, electricity_rate_coordinator, meter, point))
          entities.append(
            OctopusEnergyElectricityCurrentStandingCharge(hass, electricity_standing_charges_coordinator, meter, point)
          )
          entities.append(
            OctopusEnergyElectricityCurrentRatesDataLastRetrieved(hass, electricity_rate_coordinator, meter, point)
          )
          entities.append(
            OctopusEnergyElectricityCurrentStandingChargeDataLastRetrieved(
              hass, electricity_standing_charges_coordinator, meter, point
            )
          )

          debug_override = await async_get_meter_debug_override(hass, mpan, serial_number)
          intelligent_rate_mode = (
            config[CONFIG_MAIN_INTELLIGENT_SETTINGS][CONFIG_MAIN_INTELLIGENT_RATE_MODE]
            if CONFIG_MAIN_INTELLIGENT_SETTINGS in config
            and CONFIG_MAIN_INTELLIGENT_RATE_MODE in config[CONFIG_MAIN_INTELLIGENT_SETTINGS]
            else CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES
          )
          previous_consumption_coordinator = await async_create_previous_consumption_and_rates_coordinator(
            hass,
            account_id,
            client,
            mpan,
            serial_number,
            True,
            meter["is_smart_meter"],
            intelligent_rate_mode,
            debug_override.tariff if debug_override is not None else None,
          )
          entities.append(
            OctopusEnergyPreviousAccumulativeElectricityConsumption(
              hass, client, previous_consumption_coordinator, account_id, meter, point
            )
          )
          entities.append(
            OctopusEnergyPreviousAccumulativeElectricityCost(hass, previous_consumption_coordinator, meter, point)
          )
          entities.append(
            OctopusEnergyPowerDownBaseline(
              hass,
              power_up_down_coordinator,
              previous_consumption_coordinator,
              meter,
              point,
              account_debug_override.mock_power_down_baseline if account_debug_override is not None else False,
            )
          )
          entities.append(
            OctopusEnergyElectricityPreviousConsumptionAndRatesDataLastRetrieved(
              hass, previous_consumption_coordinator, meter, point
            )
          )

          if legacy_saving_sessions_free_electricity_present:
            entities.append(
              OctopusEnergySavingSessionBaseline(
                hass,
                power_up_down_coordinator,
                previous_consumption_coordinator,
                meter,
                point,
                account_debug_override.mock_power_down_baseline if account_debug_override is not None else False,
              )
            )

          if octoplus_enrolled:
            if legacy_saving_sessions_free_electricity_present:
              entities.append(
                OctopusEnergyFreeElectricitySessionBaseline(
                  hass,
                  power_up_down_coordinator,
                  previous_consumption_coordinator,
                  meter,
                  point,
                  account_debug_override.mock_power_down_baseline if account_debug_override is not None else False,
                )
              )

            entities.append(
              OctopusEnergyPowerUpBaseline(
                hass,
                power_up_down_coordinator,
                previous_consumption_coordinator,
                meter,
                point,
                account_debug_override.mock_power_down_baseline if account_debug_override is not None else False,
              )
            )

          # Create a peak override for each available peak type for our tariff
          total_unique_rates = await get_unique_electricity_rates(
            hass,
            client,
            electricity_tariff if debug_override is None or debug_override.tariff is None else debug_override.tariff,
          )
          for unique_rate_index in range(0, total_unique_rates):
            peak_type = get_peak_type(total_unique_rates, unique_rate_index)
            if peak_type is not None:
              entities.append(
                OctopusEnergyPreviousAccumulativeElectricityConsumption(
                  hass, client, previous_consumption_coordinator, account_id, meter, point, peak_type
                )
              )
              entities.append(
                OctopusEnergyPreviousAccumulativeElectricityCost(
                  hass, previous_consumption_coordinator, meter, point, peak_type
                )
              )

          if meter["is_export"] == False:
            if home_pro_client is not None:
              home_pro_consumption_coordinator = await async_create_home_pro_current_consumption_coordinator(
                hass, account_id, home_pro_client, True
              )
              entities.append(
                OctopusEnergyCurrentElectricityDemand(hass, home_pro_consumption_coordinator, meter, point)
              )
              entities.append(
                OctopusEnergyCurrentTotalElectricityConsumption(hass, home_pro_consumption_coordinator, meter, point)
              )
              entities.append(
                OctopusEnergyElectricityCurrentConsumptionHomeProDataLastRetrieved(
                  hass, home_pro_consumption_coordinator, meter, point
                )
              )

            if (
              CONFIG_MAIN_HOME_MINI_SETTINGS in config
              and CONFIG_MAIN_SUPPORTS_LIVE_CONSUMPTION in config[CONFIG_MAIN_HOME_MINI_SETTINGS]
              and config[CONFIG_MAIN_HOME_MINI_SETTINGS][CONFIG_MAIN_SUPPORTS_LIVE_CONSUMPTION] == True
            ):
              live_consumption_refresh_in_minutes = CONFIG_DEFAULT_LIVE_ELECTRICITY_CONSUMPTION_REFRESH_IN_MINUTES
              if CONFIG_MAIN_LIVE_ELECTRICITY_CONSUMPTION_REFRESH_IN_MINUTES in config[CONFIG_MAIN_HOME_MINI_SETTINGS]:
                live_consumption_refresh_in_minutes = config[CONFIG_MAIN_HOME_MINI_SETTINGS][
                  CONFIG_MAIN_LIVE_ELECTRICITY_CONSUMPTION_REFRESH_IN_MINUTES
                ]

              mini_not_available_key = safe_repair_key("octopus_mini_not_valid_electricity_{}_{}", mpan, serial_number)
              if meter["device_id"] is not None and meter["device_id"] != "":
                consumption_coordinator = await async_create_current_consumption_coordinator(
                  hass, account_id, client, meter["device_id"], live_consumption_refresh_in_minutes
                )
                entities.append(OctopusEnergyCurrentElectricityConsumption(hass, consumption_coordinator, meter, point))
                entities.append(
                  OctopusEnergyCurrentAccumulativeElectricityConsumption(
                    hass,
                    consumption_coordinator,
                    electricity_rate_coordinator,
                    electricity_standing_charges_coordinator,
                    meter,
                    point,
                  )
                )
                entities.append(
                  OctopusEnergyCurrentAccumulativeElectricityCost(
                    hass,
                    consumption_coordinator,
                    electricity_rate_coordinator,
                    electricity_standing_charges_coordinator,
                    meter,
                    point,
                  )
                )
                entities.append(
                  OctopusEnergyCurrentElectricityIntervalAccumulativeConsumption(
                    hass, consumption_coordinator, power_up_down_coordinator, meter, point
                  )
                )
                entities.append(
                  OctopusEnergyElectricityCurrentConsumptionDataLastRetrieved(
                    hass, consumption_coordinator, meter, point
                  )
                )
                entities.append(OctopusEnergyCurrentTotalElectricityExport(hass, consumption_coordinator, meter, point))

                if home_pro_client is None:
                  entities.append(OctopusEnergyCurrentElectricityDemand(hass, consumption_coordinator, meter, point))
                  entities.append(
                    OctopusEnergyCurrentTotalElectricityConsumption(hass, consumption_coordinator, meter, point)
                  )

                # Create a peak override for each available peak type for our tariff
                for unique_rate_index in range(0, total_unique_rates):
                  peak_type = get_peak_type(total_unique_rates, unique_rate_index)
                  if peak_type is not None:
                    entities.append(
                      OctopusEnergyCurrentAccumulativeElectricityConsumption(
                        hass,
                        consumption_coordinator,
                        electricity_rate_coordinator,
                        electricity_standing_charges_coordinator,
                        meter,
                        point,
                        peak_type,
                      )
                    )
                    entities.append(
                      OctopusEnergyCurrentAccumulativeElectricityCost(
                        hass,
                        consumption_coordinator,
                        electricity_rate_coordinator,
                        electricity_standing_charges_coordinator,
                        meter,
                        point,
                        peak_type,
                      )
                    )

                ir.async_delete_issue(hass, DOMAIN, mini_not_available_key)
              else:
                ir.async_create_issue(
                  hass,
                  DOMAIN,
                  mini_not_available_key,
                  is_fixable=False,
                  severity=ir.IssueSeverity.ERROR,
                  learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/repairs/octopus_mini_not_valid",
                  translation_key="octopus_mini_not_valid",
                  translation_placeholders={
                    "type": "electricity",
                    "account_id": account_id,
                    "mpan_mprn": mpan,
                    "serial_number": serial_number,
                  },
                )
      else:
        for meter in point["meters"]:
          _LOGGER.info(
            f"Skipping electricity meter due to no active agreement; mpan: {point['mpan']}; serial number: {meter['serial_number']}"
          )
        _LOGGER.info(f"agreements: {point['agreements']}")
  else:
    _LOGGER.info("No electricity meters available")

  if len(account_info["gas_meter_points"]) > 0:
    calorific_value = DEFAULT_CALORIFIC_VALUE
    if CONFIG_MAIN_CALORIFIC_VALUE in config:
      calorific_value = config[CONFIG_MAIN_CALORIFIC_VALUE]

    gas_price_cap = None
    if CONFIG_MAIN_PRICE_CAP_SETTINGS in config and CONFIG_MAIN_GAS_PRICE_CAP in config[CONFIG_MAIN_PRICE_CAP_SETTINGS]:
      gas_price_cap = config[CONFIG_MAIN_PRICE_CAP_SETTINGS][CONFIG_MAIN_GAS_PRICE_CAP]

    for point in account_info["gas_meter_points"]:
      # We only care about points that have active agreements
      gas_tariff = get_active_tariff(now, point["agreements"])
      if gas_tariff is not None:
        for meter in point["meters"]:
          mprn = point["mprn"]
          serial_number = meter["serial_number"]

          # Delete legacy issues
          ir.async_delete_issue(hass, DOMAIN, "octopus_mini_not_valid_gas_{}_{}".format(mprn, serial_number))

          _LOGGER.info(f"Adding gas meter; mprn: {mprn}; serial number: {serial_number}")

          gas_rate_coordinator = await async_setup_gas_rates_coordinator(hass, account_id, client, mprn, serial_number)
          gas_standing_charges_coordinator = await async_setup_gas_standing_charges_coordinator(
            hass, account_id, mprn, serial_number
          )

          entities.append(OctopusEnergyGasCurrentRate(hass, gas_rate_coordinator, meter, point, gas_price_cap))
          entities.append(OctopusEnergyGasPreviousRate(hass, gas_rate_coordinator, meter, point))
          entities.append(OctopusEnergyGasNextRate(hass, gas_rate_coordinator, meter, point))
          entities.append(OctopusEnergyGasCurrentStandingCharge(hass, gas_standing_charges_coordinator, meter, point))
          entities.append(OctopusEnergyGasCurrentRatesDataLastRetrieved(hass, gas_rate_coordinator, meter, point))
          entities.append(
            OctopusEnergyGasCurrentStandingChargeDataLastRetrieved(hass, gas_standing_charges_coordinator, meter, point)
          )

          debug_override = await async_get_meter_debug_override(hass, mprn, serial_number)
          intelligent_rate_mode = (
            config[CONFIG_MAIN_INTELLIGENT_SETTINGS][CONFIG_MAIN_INTELLIGENT_RATE_MODE]
            if CONFIG_MAIN_INTELLIGENT_SETTINGS in config
            and CONFIG_MAIN_INTELLIGENT_RATE_MODE in config[CONFIG_MAIN_INTELLIGENT_SETTINGS]
            else CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES
          )
          previous_consumption_coordinator = await async_create_previous_consumption_and_rates_coordinator(
            hass,
            account_id,
            client,
            mprn,
            serial_number,
            False,
            None,
            intelligent_rate_mode,
            debug_override.tariff if debug_override is not None and debug_override.tariff is not None else None,
          )
          entities.append(
            OctopusEnergyPreviousAccumulativeGasConsumptionCubicMeters(
              hass, client, previous_consumption_coordinator, account_id, meter, point, calorific_value
            )
          )
          entities.append(
            OctopusEnergyPreviousAccumulativeGasConsumptionKwh(
              hass, previous_consumption_coordinator, meter, point, calorific_value
            )
          )
          entities.append(
            OctopusEnergyPreviousAccumulativeGasCost(
              hass, previous_consumption_coordinator, meter, point, calorific_value
            )
          )
          entities.append(
            OctopusEnergyGasPreviousConsumptionAndRatesDataLastRetrieved(
              hass, previous_consumption_coordinator, meter, point
            )
          )

          entity_ids_to_migrate.append(
            {
              "old": f"octopus_energy_gas_{serial_number}_{mprn}_previous_accumulative_consumption",
              "new": f"octopus_energy_gas_{serial_number}_{mprn}_previous_accumulative_consumption_m3",
            }
          )

          if home_pro_client is not None:
            home_pro_consumption_coordinator = await async_create_home_pro_current_consumption_coordinator(
              hass, account_id, home_pro_client, False
            )
            entities.append(
              OctopusEnergyCurrentTotalGasConsumptionKwh(
                hass, home_pro_consumption_coordinator, meter, point, calorific_value
              )
            )
            entities.append(
              OctopusEnergyCurrentTotalGasConsumptionCubicMeters(
                hass, home_pro_consumption_coordinator, meter, point, calorific_value
              )
            )
            entities.append(
              OctopusEnergyGasCurrentConsumptionHomeProDataLastRetrieved(
                hass, home_pro_consumption_coordinator, meter, point
              )
            )

          if (
            CONFIG_MAIN_HOME_MINI_SETTINGS in config
            and CONFIG_MAIN_SUPPORTS_LIVE_CONSUMPTION in config[CONFIG_MAIN_HOME_MINI_SETTINGS]
            and config[CONFIG_MAIN_HOME_MINI_SETTINGS][CONFIG_MAIN_SUPPORTS_LIVE_CONSUMPTION] == True
          ):
            live_consumption_refresh_in_minutes = CONFIG_DEFAULT_LIVE_GAS_CONSUMPTION_REFRESH_IN_MINUTES
            if CONFIG_MAIN_LIVE_GAS_CONSUMPTION_REFRESH_IN_MINUTES in config[CONFIG_MAIN_HOME_MINI_SETTINGS]:
              live_consumption_refresh_in_minutes = config[CONFIG_MAIN_HOME_MINI_SETTINGS][
                CONFIG_MAIN_LIVE_GAS_CONSUMPTION_REFRESH_IN_MINUTES
              ]

            mini_not_available_key = safe_repair_key("octopus_mini_not_valid_gas_{}_{}", mprn, serial_number)
            if meter["device_id"] is not None and meter["device_id"] != "":
              consumption_coordinator = await async_create_current_consumption_coordinator(
                hass, account_id, client, meter["device_id"], live_consumption_refresh_in_minutes
              )
              entities.append(OctopusEnergyCurrentGasConsumption(hass, consumption_coordinator, meter, point))
              entities.append(
                OctopusEnergyCurrentAccumulativeGasConsumptionKwh(
                  hass,
                  consumption_coordinator,
                  gas_rate_coordinator,
                  gas_standing_charges_coordinator,
                  meter,
                  point,
                  calorific_value,
                )
              )
              entities.append(
                OctopusEnergyCurrentAccumulativeGasConsumptionCubicMeters(
                  hass,
                  consumption_coordinator,
                  gas_rate_coordinator,
                  gas_standing_charges_coordinator,
                  meter,
                  point,
                  calorific_value,
                )
              )
              entities.append(
                OctopusEnergyCurrentAccumulativeGasCost(
                  hass,
                  consumption_coordinator,
                  gas_rate_coordinator,
                  gas_standing_charges_coordinator,
                  meter,
                  point,
                  calorific_value,
                )
              )
              entities.append(
                OctopusEnergyGasCurrentConsumptionDataLastRetrieved(hass, consumption_coordinator, meter, point)
              )

              if home_pro_client is None:
                entities.append(
                  OctopusEnergyCurrentTotalGasConsumptionKwh(
                    hass, consumption_coordinator, meter, point, calorific_value
                  )
                )
                entities.append(
                  OctopusEnergyCurrentTotalGasConsumptionCubicMeters(
                    hass, consumption_coordinator, meter, point, calorific_value
                  )
                )

              entity_ids_to_migrate.append(
                {
                  "old": f"octopus_energy_gas_{serial_number}_{mprn}_current_accumulative_consumption",
                  "new": f"octopus_energy_gas_{serial_number}_{mprn}_current_accumulative_consumption_kwh",
                }
              )

              ir.async_delete_issue(hass, DOMAIN, mini_not_available_key)
            else:
              ir.async_create_issue(
                hass,
                DOMAIN,
                mini_not_available_key,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                learn_more_url="https://bottlecapdave.github.io/HomeAssistant-OctopusEnergy/repairs/octopus_mini_not_valid",
                translation_key="octopus_mini_not_valid",
                translation_placeholders={
                  "type": "gas",
                  "account_id": account_id,
                  "mpan_mprn": mprn,
                  "serial_number": serial_number,
                },
              )
      else:
        for meter in point["meters"]:
          _LOGGER.info(
            f"Skipping gas meter due to no active agreement; mprn: {point['mprn']}; serial number: {meter['serial_number']}"
          )
        _LOGGER.info(f"agreements: {point['agreements']}")
  else:
    _LOGGER.info("No gas meters available")

  mock_heat_pump = account_debug_override.mock_heat_pump if account_debug_override is not None else False
  if mock_heat_pump:
    heat_pump_id = get_mock_heat_pump_id()
    key = DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_KEY.format(heat_pump_id)
    coordinator = hass.data[DOMAIN][account_id][
      DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_COORDINATOR.format(heat_pump_id)
    ]
    entities.extend(
      setup_heat_pump_sensors(hass, account_id, heat_pump_id, hass.data[DOMAIN][account_id][key].data, coordinator)
    )
  else:
    heat_pump_ids = (
      hass.data[DOMAIN][account_id][DATA_HEAT_PUMP_IDS] if DATA_HEAT_PUMP_IDS in hass.data[DOMAIN][account_id] else []
    )
    for heat_pump_id in heat_pump_ids:
      key = DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_KEY.format(heat_pump_id)
      coordinator = hass.data[DOMAIN][account_id][
        DATA_HEAT_PUMP_CONFIGURATION_AND_STATUS_COORDINATOR.format(heat_pump_id)
      ]
      entities.extend(
        setup_heat_pump_sensors(hass, account_id, heat_pump_id, hass.data[DOMAIN][account_id][key].data, coordinator)
      )

  # Migrate entity ids that might have changed
  # for item in entity_ids_to_migrate:
  #   entity_id = registry.async_get_entity_id("sensor", DOMAIN, item["old"])
  #   if entity_id is not None:
  #     try:
  #       _LOGGER.info(f'Migrating entity id and unique id for {item["old"]} to {item["new"]}')
  #       registry.async_update_entity(entity_id, new_entity_id=f'sensor.{item["new"]}'.lower(), new_unique_id=item["new"])
  #     except Exception as e:
  #       _LOGGER.warning(f'Failed to migrate entity id and unique id for {item["old"]} to {item["new"]} - {e}')

  async_add_entities(entities)


def setup_heat_pump_sensors(
  hass: HomeAssistant, account_id: str, heat_pump_id: str, heat_pump_response: HeatPumpResponse, coordinator
):
  entities = []

  if heat_pump_response is None:
    return entities

  if heat_pump_response.heatPumpControllerConfiguration is not None:
    if coordinator is not None:
      entities.append(
        OctopusEnergyHeatPumpDataLastRetrieved(
          hass, coordinator, account_id, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
        )
      )

    entities.append(
      OctopusEnergyHeatPumpFixedTargetFlowTemperature(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )
    entities.append(
      OctopusEnergyHeatPumpWeatherCompensationMinimumTemperature(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )
    entities.append(
      OctopusEnergyHeatPumpWeatherCompensationMaximumTemperature(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

    for zone in heat_pump_response.heatPumpControllerConfiguration.zones:
      if zone.configuration is not None and zone.configuration.sensors is not None:
        if zone.configuration.enabled == False:
          continue

        for sensor in zone.configuration.sensors:
          if sensor.enabled == False:
            continue

          entities.append(
            OctopusEnergyHeatPumpSensorTemperature(
              hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump, sensor
            )
          )

          if sensor.type == "ZIGBEE":
            entities.append(
              OctopusEnergyHeatPumpSensorHumidity(
                hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump, sensor
              )
            )

            entities.append(
              OctopusEnergyHeatPumpSensorBattery(
                hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump, sensor
              )
            )

    entities.append(
      OctopusEnergyHeatPumpLifetimeEnergyInput(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

    entities.append(
      OctopusEnergyHeatPumpLifetimeHeatOutput(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

    entities.append(
      OctopusEnergyHeatPumpLifetimeSCoP(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

    entities.append(
      OctopusEnergyHeatPumpLivePowerInput(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

    entities.append(
      OctopusEnergyHeatPumpLiveHeatOutput(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

    entities.append(
      OctopusEnergyHeatPumpLiveCoP(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

    entities.append(
      OctopusEnergyHeatPumpLiveOutdoorTemperature(
        hass, coordinator, heat_pump_id, heat_pump_response.heatPumpControllerConfiguration.heatPump
      )
    )

  return entities


async def async_setup_cost_sensors(hass: HomeAssistant, entry, config, async_add_entities):
  account_id = config[CONFIG_ACCOUNT_ID]
  account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT]
  account_info = account_result.account if account_result is not None else None
  if account_info is None:
    _LOGGER.error(f"Account information is not available for {account_id}")
    return
  client = hass.data[DOMAIN][account_id][DATA_CLIENT]

  mpan = config[CONFIG_COST_TRACKER_MPAN]

  now = utcnow()
  for point in account_info["electricity_meter_points"]:
    tariff = get_active_tariff(now, point["agreements"])
    if tariff is not None:
      # For backwards compatibility, pick the first applicable meter
      if point["mpan"] == mpan or mpan is None:
        for meter in point["meters"]:
          serial_number = meter["serial_number"]
          coordinator = hass.data[DOMAIN][account_id][
            DATA_ELECTRICITY_RATES_COORDINATOR_KEY.format(mpan, serial_number)
          ]

          device_registry = dr.async_get(hass)
          entity_registry = er.async_get(hass)

          source_entity_id = config[CONFIG_COST_TRACKER_TARGET_ENTITY_ID]

          device_id = None
          if source_entity_id:
            entity = entity_registry.async_get(source_entity_id)
            if entity:
              device_id = entity.device_id

          device_entry = None
          if device_id is not None:
            device_entry = device_registry.async_get(device_id)

          sensor = OctopusEnergyCostTrackerSensor(hass, coordinator, entry, config, device_entry)

          entities = [
            sensor,
            OctopusEnergyCostTrackerWeekSensor(hass, entry, config, device_entry, sensor.unique_id),
            OctopusEnergyCostTrackerMonthSensor(hass, entry, config, device_entry, sensor.unique_id),
          ]

          debug_override = await async_get_meter_debug_override(hass, mpan, serial_number)
          total_unique_rates = await get_unique_electricity_rates(
            hass, client, tariff if debug_override is None or debug_override.tariff is None else debug_override.tariff
          )
          if has_peak_rates(total_unique_rates):
            for unique_rate_index in range(0, total_unique_rates):
              peak_type = get_peak_type(total_unique_rates, unique_rate_index)
              if peak_type is not None:
                peak_sensor = OctopusEnergyCostTrackerSensor(hass, coordinator, entry, config, device_entry, peak_type)

                entities.append(peak_sensor)
                entities.append(
                  OctopusEnergyCostTrackerWeekSensor(
                    hass, entry, config, device_entry, peak_sensor.unique_id, peak_type
                  )
                )
                entities.append(
                  OctopusEnergyCostTrackerMonthSensor(
                    hass, entry, config, device_entry, peak_sensor.unique_id, peak_type
                  )
                )

          async_add_entities(entities)
          break


async def async_setup_tariff_comparison_sensors(hass: HomeAssistant, entry, config, async_add_entities):
  account_id = config[CONFIG_ACCOUNT_ID]
  account_result = hass.data[DOMAIN][account_id][DATA_ACCOUNT]
  account_info = account_result.account if account_result is not None else None
  if account_info is None:
    _LOGGER.error(f"Account information is not available for {account_id}")
    return
  client = hass.data[DOMAIN][account_id][DATA_CLIENT]

  mpan_mprn = config[CONFIG_TARIFF_COMPARISON_MPAN_MPRN]

  calorific_value = DEFAULT_CALORIFIC_VALUE
  config_entries = hass.config_entries.async_entries(DOMAIN, include_ignore=False)
  for entry in config_entries:
    config_entry_data = dict(entry.data)

    if (
      config_entry_data[CONFIG_KIND] == CONFIG_KIND_ACCOUNT
      and config_entry_data[CONFIG_ACCOUNT_ID] == account_id
      and CONFIG_MAIN_CALORIFIC_VALUE in config_entry_data
    ):
      calorific_value = config_entry_data[CONFIG_MAIN_CALORIFIC_VALUE]

  now = utcnow()
  for point in account_info["electricity_meter_points"]:
    tariff = get_active_tariff(now, point["agreements"])
    if tariff is not None:
      if point["mpan"] == mpan_mprn:
        for meter in point["meters"]:
          serial_number = meter["serial_number"]
          coordinator = hass.data[DOMAIN][account_id][
            DATA_PREVIOUS_CONSUMPTION_COORDINATOR_KEY.format(mpan_mprn, serial_number)
          ]
          entities = [
            OctopusEnergyPreviousAccumulativeElectricityCostOverride(
              hass, account_id, coordinator, client, meter, point, config
            ),
          ]

          async_add_entities(entities)
          break

  now = utcnow()
  for point in account_info["gas_meter_points"]:
    tariff = get_active_tariff(now, point["agreements"])
    if tariff is not None:
      if point["mprn"] == mpan_mprn:
        for meter in point["meters"]:
          serial_number = meter["serial_number"]
          coordinator = hass.data[DOMAIN][account_id][
            DATA_PREVIOUS_CONSUMPTION_COORDINATOR_KEY.format(mpan_mprn, serial_number)
          ]
          entities = [
            OctopusEnergyPreviousAccumulativeGasCostOverride(
              hass, account_id, coordinator, client, meter, point, calorific_value, config
            ),
          ]

          async_add_entities(entities)
          break
