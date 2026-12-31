import base64
import logging
import json
from functools import wraps
from collections.abc import Callable, Coroutine
from typing import Any, List
import aiohttp
import asyncio
from pydantic import ValidationError
from asyncio import TimeoutError
from datetime import datetime, timedelta, time, timezone

from homeassistant.util.dt import as_utc, now, as_local, parse_datetime, parse_date

from ..const import (
  ACCOUNT_BALANCE_TRANSACTIONS_TO_RETRIEVE,
  INTEGRATION_VERSION,
  INTELLIGENT_DEVICE_KIND_ELECTRIC_VEHICLE_CHARGERS,
)

from ..utils import (
  is_day_night_tariff,
)

from .intelligent_device import IntelligentDevice
from .octoplus import RedeemOctoplusPointsResponse
from .scratchcard import OctoplusScratchcardResponse
from .account_balance import AccountBalanceResponse
from .intelligent_dispatches import DecimalReading, IntelligentDispatchItem, IntelligentDispatches
from .saving_sessions import JoinSavingSessionResponse, SavingSession, SavingSessionsResponse
from .wheel_of_fortune import WheelOfFortuneSpinsResponse
from .free_electricity_sessions import FreeElectricitySession, FreeElectricitySessionsResponse
from .heat_pump import HeatPumpResponse
from .intelligent_device_settings import IntelligentDeviceSettingPreferenceSchedule, IntelligentDeviceSettings
from .diagnostics import graphql_error_codes, response_context

_LOGGER = logging.getLogger(__name__)

# Octopus rate limit token retrieval per account. A failed attempt does not
# update our token expiry, so without a cooldown every subsequent request
# attempts to retrieve a new token, which keeps the rate limit tripped.
MINIMUM_TOKEN_RETRIEVAL_COOLDOWN_IN_MINUTES = 1
MAXIMUM_TOKEN_RETRIEVAL_COOLDOWN_IN_MINUTES = 30

api_token_query = """mutation {{
	obtainKrakenToken(input: {{ APIKey: "{api_key}" }}) {{
		token
    refreshToken
    refreshExpiresIn
	}}
}}"""

api_token_refresh_query = """mutation {{
	obtainKrakenToken(input: {{ refreshToken: "{refresh_token}" }}) {{
		token
    refreshToken
    refreshExpiresIn
	}}
}}"""

account_query = """query {{
  octoplusAccountInfo(accountNumber: "{account_id}") {{
    enrollmentStatus
  }}
  properties(accountNumber: "{account_id}") {{
      id
      occupancyPeriods {{
              effectiveTo
            }}
    }}
  account(accountNumber: "{account_id}") {{
    
    electricityAgreements(active: true) {{
			meterPoint {{
				mpan
				direction
				meters(includeInactive: false) {{
          activeFrom
          activeTo
          makeAndType
					serialNumber
          makeAndType
          meterType
          smartExportElectricityMeter {{
						deviceId
            manufacturer
            model
            firmwareVersion
					}}
          smartImportElectricityMeter {{
						deviceId
            manufacturer
            model
            firmwareVersion
					}}
				}}
				agreements(includeInactive: true) {{
					validFrom
					validTo
          tariff {{
            ... on TariffType {{
              productCode
              tariffCode
            }}
          }}
				}}
			}}
    }}
    gasAgreements(active: true) {{
			meterPoint {{
				mprn
				meters(includeInactive: false) {{
          activeFrom
          activeTo
					serialNumber
          consumptionUnits
          modelName
          mechanism
          smartGasMeter {{
						deviceId
            manufacturer
            model
            firmwareVersion
					}}
				}}
				agreements(includeInactive: true) {{
					validFrom
					validTo
					tariff {{
						tariffCode
            productCode
					}}
				}}
			}}
    }}
  }}
}}"""

live_consumption_query = """query {{
	smartMeterTelemetry(
    deviceId: "{device_id}"
    grouping: HALF_HOURLY 
		start: "{period_from}"
		end: "{period_to}"
	) {{
    readAt
    consumption
		consumptionDelta
    demand
    export
	}}
}}"""

intelligent_dispatches_query = """query {{
  devices(accountNumber: "{account_id}", deviceId: "{device_id}") {{
		id
    status {{
      currentState
      ... on SmartFlexVehicleStatus {{
        stateOfCharge {{
          value
          timestamp
        }}
      }}
      ... on SmartFlexChargePointStatus {{
        stateOfCharge {{
          value
          timestamp
        }}
      }}
    }}
  }}
  flexPlannedDispatches(deviceId:"{device_id}") {{
    start
    end
    type
    energyAddedKwh
  }}
	completedDispatches(accountNumber: "{account_id}") {{
		start
		end
    delta
    meta {{
			source
      location
		}}
	}}
}}"""

intelligent_device_query = """query {{
  electricVehicles {{
		make
		models {{
			model
			batterySize
		}}
	}}
	chargePointVariants {{
		make
		models {{
			model
			powerInKw
		}}
	}}
  devices(accountNumber: "{account_id}") {{
		id
		provider
    capabilities {{
      __typename
      capabilitySupport {{ 
        supportType 
      }}
    }}
		deviceType
    status {{
      currentState
    }}
		__typename
		... on SmartFlexVehicle {{
			make
			model
		}}
		... on SmartFlexChargePoint {{
			make
			model
		}}
	}}
}}"""

intelligent_settings_query = """query {{
  devices(accountNumber: "{account_id}", deviceId: "{device_id}") {{
		id
    status {{
      isSuspended
    }}
    preferences {{
      targetType
      unit
      mode
      schedules {{
        dayOfWeek
        time
        min
        max
        upperLimit
      }}
    }}
	}}
}}"""

intelligent_settings_mutation = """mutation {{
  setDevicePreferences(input: {{
    deviceId: "{device_id}"
    mode: CHARGE
    unit: PERCENTAGE
    schedules: [{schedules}]
  }}) {{
    id
  }}
}}"""

intelligent_settings_mutation_schedule = """{{
  dayOfWeek: {day_of_week}
  time: "{target_time}"
  max: "{target_percentage}"
}}"""

intelligent_turn_on_bump_charge_mutation = """mutation {{
	updateBoostCharge(input: {{
    deviceId: "{device_id}"
    action: BOOST
  }}) {{
    id
  }}
}}"""

intelligent_turn_off_bump_charge_mutation = """mutation {{
	updateBoostCharge(input: {{
    deviceId: "{device_id}"
    action: CANCEL
  }}) {{
    id
  }}
}}"""

intelligent_turn_on_smart_charge_mutation = """mutation {{
  updateDeviceSmartControl(input: {{
    deviceId: "{device_id}"
    action: UNSUSPEND
  }}) {{
    id
  }}
}}"""

intelligent_turn_off_smart_charge_mutation = """mutation {{
  updateDeviceSmartControl(input: {{
    deviceId: "{device_id}"
    action: SUSPEND
  }}) {{
    id
  }}
}}"""

intelligent_set_charging_duration_capped_mutation = """mutation {{
  updateIsChargingDurationCapped(input: {{
    deviceId: "{device_id}"
    enabled: {enabled}
  }}) {{
    id
  }}
}}"""

octoplus_points_query = """query octoplus_points {
	loyaltyPointLedgers {
		balanceCarriedForward
  }
}"""

octoplus_scratchcard_query = """query getActiveScratchcardDataV1($accountNumber: String!) {
  octoplusActiveScratchcardData(accountNumber: $accountNumber) {
    activeSession {
      startsAt
      endsAt
      externalReference
    }
    scratchcard {
      externalReference
      status
      offer {
        slug
        featureDisplayText
      }
      prize {
        __typename
      }
    }
  }
}"""

account_balance_query = """query getAccountBalance($accountNumber: String!, $transactionsToRetrieve: Int!) {
  account(accountNumber: $accountNumber) {
    balance(includeAllLedgers: true)
    transactions(first: $transactionsToRetrieve, orderBy: POSTED_DATE_DESC, includeAllLedgers: true) {
      edges {
        node {
          __typename
          id
          postedDate
          title
          amount
          balanceCarriedForward
          ... on Charge {
            isExport
            consumption {
              startDate
              endDate
              quantity
              unit
            }
          }
        }
      }
    }
  }
}"""

backend_octoplus_saving_session_join_mutation = """mutation {{
	joinSavingSessionsEvent(input: {{
		accountNumber: "{account_id}"
		eventCode: "{event_code}"
	}}) {{
		joinedEventCodes
	}}
}}
"""

backend_octoplus_saving_session_query = """query {{
	savingSessions {{
    events(includeDev: false) {{
			id
      code
			rewardPerKwhInOctoPoints
			startAt
			endAt
      devEvent
      targetRegion {{
        regionId
      }}
      eventType
      capacityStatus
      tokenCost
		}}
		account(accountNumber: "{account_id}") {{
      signedUpMeterPoint {{
        regionId
      }}
			hasJoinedCampaign
      tokenBalance
			joinedEvents {{
				eventId
				startAt
				endAt
        rewardGivenInOctoPoints
        eventType
			}}
		}}
	}}
}}"""

backend_redeem_weekend_happy_hour_mutation = """mutation {{
	bookSavingSessionsWeekendHappyHourEvent(input: {{
		accountNumber: "{account_id}"
		eventCode: "{event_code}"
	}}) {{
    bookedEvent {{
		  eventId
    }}
	}}
}}"""

backend_wheel_of_fortune_query = """query {{
  electricity: wheelOfFortuneSpinsAllowed(fuelType:ELECTRICITY, accountNumber: "{account_id}") {{
    spinsAllowed
  }}
  gas: wheelOfFortuneSpinsAllowed(fuelType:GAS, accountNumber: "{account_id}") {{
    spinsAllowed
  }}
}}"""

backend_wheel_of_fortune_mutation = """mutation {{
  spinWheelOfFortune(input: {{ accountNumber: "{account_id}", fuelType: {fuel_type} }}) {{
    prize {{
      value
    }}
  }}
}}"""

redeem_octoplus_points_account_credit_mutation = """mutation {{
  redeemLoyaltyPointsForAccountCredit(input: {{
    accountNumber: "{account_id}",
    points: {points}
  }}) {{
    pointsRedeemed
  }}
}}
"""

backend_heat_pump_set_zone_mode_without_setpoint_mutation = """
mutation {{
  heatPumpSetZoneMode(accountNumber: "{account_id}", euid: "{euid}", operationParameters: {{
    zone: {zone_id},
    mode: {zone_mode}
  }}) {{
    transactionId
  }}
}}
"""

backend_heat_pump_set_zone_mode_with_setpoint_mutation = """
mutation {{
  heatPumpSetZoneMode(accountNumber: "{account_id}", euid: "{euid}", operationParameters: {{
    zone: {zone_id},
    mode: {zone_mode},
    setpointInCelsius: {target_temperature}
  }}) {{
    transactionId
  }}
}}
"""

backend_heat_pump_boost_zone_mutation = """
mutation {{
  heatPumpSetZoneMode(accountNumber: "{account_id}", euid: "{euid}", operationParameters: {{
    zone: {zone_id},
    mode: BOOST,
    setpointInCelsius: {target_temperature},
    endAt: "{end_at}"
  }}) {{
    transactionId
  }}
}}
"""

backend_heat_pump_update_flow_temp_config_mutation = """
mutation {{
  heatPumpUpdateFlowTemperatureConfiguration(
    accountNumber: "{account_id}"
    euid: "{euid}"
    flowTemperatureInput: {{
      useWeatherCompensation: {weather_comp_enabled}, 
      flowTemperature: {{
        value: "{fixed_flow_temperature}", 
        unit: DEGREES_CELSIUS
      }}, 
      weatherCompensationValues: {{
        minimum: {{
          value: "{weather_comp_min_temperature}", 
          unit: DEGREES_CELSIUS
        }}, 
        maximum: {{
          value: "{weather_comp_max_temperature}", 
          unit: DEGREES_CELSIUS
        }}
      }}
    }}
  ) {{
    transactionIds {{
      transactionId
    }}
  }}
}}
"""

backend_heat_pump_status_and_config_query = """
query {{
  heatPumpControllerStatus(accountNumber: "{account_id}", euid: "{euid}") {{
    sensors {{
      code
      connectivity {{
        online
        retrievedAt
      }}
      telemetry {{
        temperatureInCelsius
        humidityPercentage
        voltage
        retrievedAt
      }}
    }}
    zones {{
      zone 
      telemetry {{
        setpointInCelsius
        mode
        relaySwitchedOn
        heatDemand
        retrievedAt
      }}
    }}
  }}
  heatPumpLivePerformance(accountNumber: "{account_id}", euid: "{euid}") {{
    coefficientOfPerformance
    outdoorTemperature {{
      value
      unit
    }}
    heatOutput {{
      value
      unit
    }}
    powerInput {{
      value
      unit
    }}
    readAt
  }}
  heatPumpControllerConfiguration(accountNumber: "{account_id}", euid: "{euid}") {{
    controller {{
      state
      heatPumpTimezone
      connected
    }}
    heatPump {{
      serialNumber
      model
      hardwareVersion
      maxWaterSetpoint
      minWaterSetpoint
      heatingFlowTemperature {{
        currentTemperature {{
          value
          unit
        }}
        allowableRange {{
          minimum {{
            value
            unit
          }}
          maximum {{
            value
            unit
          }}
        }}
      }}
      weatherCompensation {{
        enabled
        currentRange {{
          minimum {{
            value
            unit
          }}
          maximum {{
            value
            unit
          }}
        }}
      }}
    }}
    zones {{
      configuration {{
        code
        zoneType
        enabled
        displayName
        primarySensor
        currentOperation {{
          mode
          setpointInCelsius
          action
          end
        }}
        callForHeat
        heatDemand
        emergency
        sensors {{
          ... on ADCSensorConfiguration {{
            code
            displayName
            type
            enabled
          }}
          ... on ZigbeeSensorConfiguration {{
            code
            displayName
            type
            firmwareVersion
            boostEnabled
          }}
        }}
      }}
    }}
  }}
  heatPumpLifetimePerformance(accountNumber: "{account_id}", euid: "{euid}") {{
    seasonalCoefficientOfPerformance
    heatOutput {{
      value
      unit
    }}
    energyInput {{
      value
      unit
    }}
    readAt
  }}
}}
"""

backend_heat_pump_ids_query = """
query {{
  heatPumpControllersAtLocation(accountNumber: "{account_id}", propertyId: "{property_id}") {{
    controller {{
      euid
    }}
  }}
}}
"""

backend_heat_pump_set_hush_mode_mutation = """
mutation {{
  heatPumpSetHushMode(accountNumber: "{account_id}" euid: "{euid}" hushModeEnabled: {is_enabled}) {{
    transactionId
  }}
}}
"""

power_down_event_types = ["TURN_DOWN"]
power_up_event_types = ["TURN_UP", "WEEKEND_HAPPY_HOUR"]
non_live_intelligent_device_states = [
  "AUTHENTICATION_PENDING",
  "AUTHENTICATION_FAILED",
  "AUTHENTICATION_COMPLETE",
  "TEST_CHARGE_IN_PROGRESS",
  "TEST_CHARGE_FAILED",
  "TEST_CHARGE_NOT_AVAILABLE",
  "RETIRED",
]

user_agent_value = "bottlecapdave-ha-octopus-energy"

integration_context_header = "Ha-Integration-Context"

# Not a fan of this, but no other way to identify this type of tariff. Hopefully OE don't change their tariff structure
intelligent_tariffs = [
  "IOG-SMB",
]


def get_valid_from(rate):
  return rate["valid_from"]


def get_start(rate):
  return (rate["start"].timestamp(), rate["start"].fold)


def rates_to_thirty_minute_increments(
  data,
  period_from: datetime,
  period_to: datetime,
  tariff_code: str,
  price_cap: float | None = None,
  favour_direct_debit_rates=True,
):
  """Process the collection of rates to ensure they're in 30 minute periods"""
  starting_period_from = period_from
  results = []
  if "results" in data:
    items = data["results"]
    items.sort(key=get_valid_from)

    # We need to normalise our data into 30 minute increments so that all of our rates across all tariffs are the same and it's
    # easier to calculate our target rate sensors
    for item in items:
      if (
        "payment_method" in item
        and item["payment_method"] is not None
        and (
          (item["payment_method"].lower() == "direct_debit" and favour_direct_debit_rates != True)
          or (item["payment_method"].lower() != "direct_debit" and favour_direct_debit_rates != False)
        )
      ):
        continue

      value_inc_vat = _parse_response_number(float, item["value_inc_vat"])

      is_capped = False
      if price_cap is not None and value_inc_vat > price_cap:
        value_inc_vat = price_cap
        is_capped = True

      if "valid_from" in item and item["valid_from"] is not None:
        valid_from = as_utc(parse_datetime(item["valid_from"]))

        # If we're on a fixed rate, then our current time could be in the past so we should go from
        # our target period from date otherwise we could be adjusting times quite far in the past
        if valid_from < starting_period_from:
          valid_from = starting_period_from
      else:
        valid_from = starting_period_from

      # Some rates don't have end dates, so we should treat this as our period to target
      if "valid_to" in item and item["valid_to"] is not None:
        target_date = as_utc(parse_datetime(item["valid_to"]))

        # Cap our target date to our end period
        if target_date > period_to:
          target_date = period_to
      else:
        target_date = period_to

      while valid_from < target_date:
        valid_to = valid_from + timedelta(minutes=30)
        results.append(
          {
            "value_inc_vat": value_inc_vat,
            "start": valid_from,
            "end": valid_to,
            "tariff_code": tariff_code,
            "is_capped": is_capped,
          }
        )

        valid_from = valid_to
        starting_period_from = valid_to

  return results


def get_standing_charge(data: list, tariff_code: str, favour_direct_debit_rates: bool):
  for item in data:
    if (
      "payment_method" in item
      and item["payment_method"] is not None
      and (
        (item["payment_method"].lower() == "direct_debit" and favour_direct_debit_rates != True)
        or (item["payment_method"].lower() != "direct_debit" and favour_direct_debit_rates != False)
      )
    ):
      continue

    return {
      "start": parse_datetime(item["valid_from"]) if "valid_from" in item and item["valid_from"] is not None else None,
      "end": parse_datetime(item["valid_to"]) if "valid_to" in item and item["valid_to"] is not None else None,
      "value_inc_vat": _parse_response_number(float, item["value_inc_vat"]),
      "tariff_code": tariff_code,
    }

  return None


class ApiException(Exception): ...


class ServerException(ApiException): ...


class TimeoutException(ApiException): ...


class RequestException(ApiException):
  errors: list[str]

  def __init__(self, message: str, errors: list[str]):
    super().__init__(message)
    self.errors = errors


class AuthenticationException(RequestException): ...


class IntelligentBoostChargeException(RequestException):
  refusal_reason: str | None

  def __init__(self, message: str, errors: list[str], refusal_reason: str | None):
    super().__init__(message, errors)
    self.refusal_reason = refusal_reason


def _sanitize_api_errors[**P, R](method: Callable[P, Coroutine[Any, Any, R]]) -> Callable[P, Coroutine[Any, Any, R]]:
  """Keep external model/transport failures out of ordinary exception rendering."""

  @wraps(method)
  async def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
    try:
      return await method(*args, **kwargs)
    except TimeoutError:
      # aiohttp timeout errors also inherit ClientError. Keep the existing
      # timeout handlers and token-refresh cooldown behavior intact.
      raise
    except ValidationError:
      raise RequestException("Invalid API response data", ["INVALID_RESPONSE"]) from None
    except aiohttp.ClientError:
      raise RequestException("Failed to retrieve API response", ["TRANSPORT_ERROR"]) from None

  return wrapped


def _parse_response_number[R](converter: Callable[[Any], R], value: Any) -> R:
  """Parse a supplier number without echoing an invalid field's contents."""
  try:
    return converter(value)
  except (ValueError, TypeError, OverflowError):
    raise RequestException("Invalid API response number", ["INVALID_RESPONSE"]) from None


def process_boost_charge_refusal(reason: str):
  if reason == "BC_DEVICE_NOT_YET_LIVE":
    return "Device is not yet live"
  if reason == "BC_DEVICE_RETIRED":
    return "Device is retired"
  if reason == "BC_DEVICE_SUSPENDED":
    return "Device is suspended"
  if reason == "BC_DEVICE_DISCONNECTED":
    return "Device is disconnected"
  if reason == "BC_DEVICE_NOT_AT_HOME":
    return "Device is not at home"
  if reason == "BC_BOOST_CHARGE_IN_PROGRESS":
    return "Boost charge already in progress"
  if reason == "BC_DEVICE_FULLY_CHARGED":
    return "Device is already fully charged"

  return None


def process_graphql_response(
  data: Any, url: str, request_context: str, ignore_errors: bool, accepted_error_codes: list[str]
):
  if "graphql" in url and isinstance(data, dict) and "errors" in data and ignore_errors == False:
    errors = graphql_error_codes(data["errors"])
    errors_as_string = ", ".join(errors)
    _LOGGER.warning("Errors in request (%s): codes=%s", response_context(url, request_context), errors_as_string)

    response_errors = data["errors"] if isinstance(data["errors"], list) else []
    for error in response_errors:
      extensions = error.get("extensions") if isinstance(error, dict) else None
      if not isinstance(extensions, dict):
        continue

      if extensions.get("errorCode") in (
        "KT-CT-1139",
        "KT-CT-1111",
        "KT-CT-1143",
        "KT-CT-1134",
        "KT-CT-1135",
        "OE-0103",
      ):
        raise AuthenticationException(f"Authentication failed - {errors_as_string}. See logs for more details.", errors)

      if extensions.get("errorCode") in accepted_error_codes:
        return None

      if "boostChargeRefusalReasons" in extensions:
        refusal_reason = process_boost_charge_refusal(extensions["boostChargeRefusalReasons"])
        raise IntelligentBoostChargeException(
          f"Boost failed - {refusal_reason} - {errors_as_string}. See logs for more details.", errors, refusal_reason
        )

    raise RequestException(f"Failed - {errors_as_string}. See logs for more details.", errors)

  return data


def calculate_token_retrieval_cooldown(failure_count: int) -> timedelta:
  """Calculates how long to wait before attempting to retrieve a new token, based on
  the number of consecutive failures we've had while attempting to retrieve one"""
  if failure_count < 1:
    return timedelta(minutes=0)

  minutes = MINIMUM_TOKEN_RETRIEVAL_COOLDOWN_IN_MINUTES * (2 ** (failure_count - 1))
  return timedelta(minutes=min(minutes, MAXIMUM_TOKEN_RETRIEVAL_COOLDOWN_IN_MINUTES))


class OctopusEnergyApiClient:
  def __init__(
    self,
    api_key,
    electricity_price_cap=None,
    gas_price_cap=None,
    timeout_in_seconds=20,
    favour_direct_debit_rates=True,
    session: aiohttp.ClientSession | None = None,
  ):
    if api_key is None:
      raise Exception("API KEY is not set")

    self._api_key = api_key
    self._base_url = "https://api.oegb-kraken.energy"
    self._backend_base_url = "https://api.backend.octopus.energy"

    self._graphql_token = None
    self._graphql_expiration = None
    self._graphql_refresh_token = None
    self._graphql_refresh_expiration = None

    self._product_tracker_cache = dict()
    self._tariff_links_cache = dict()

    self._electricity_price_cap = electricity_price_cap
    self._gas_price_cap = gas_price_cap
    self._favour_direct_debit_rates = favour_direct_debit_rates

    # total bounds everything a request can wait on (DNS, pool, connect, read); the
    # per-phase limits keep a single stalled phase from eating the whole budget.
    self._timeout = aiohttp.ClientTimeout(
      total=max(60, timeout_in_seconds * 3), sock_connect=timeout_in_seconds, sock_read=timeout_in_seconds
    )
    self._default_headers = {"user-agent": f"{user_agent_value}/{INTEGRATION_VERSION}"}

    # A session supplied by the caller (Home Assistant's managed session) is
    # preferred: HA owns its resolver and connector and keeps them healthy. A
    # private session is only created when none is given (config flow, tests).
    self._session = session
    self._owns_session = session is None
    self._is_api_key_invalid = False
    self._token_retrieval_failures = 0
    self._token_retrieval_cooldown_until = None

    # Use asyncio locks for async methods
    self._session_lock = asyncio.Lock()
    self._refresh_token_lock = asyncio.Lock()
    self._tariff_link_lock = asyncio.Lock()

  async def async_close(self):
    async with self._session_lock:
      if self._session is not None and self._owns_session:
        await self._session.close()

  async def _create_client_session(self):
    if self._session is not None:
      return self._session

    async with self._session_lock:
      if self._session is not None:
        return self._session

      self._session = aiohttp.ClientSession(
        headers=self._default_headers, skip_auto_headers=["User-Agent"], timeout=self._timeout
      )
      return self._session

  async def async_refresh_token(self):
    """Refresh user token"""
    if self._graphql_expiration is not None and (self._graphql_expiration - timedelta(minutes=5)) > now():
      return

    async with self._refresh_token_lock:
      if self._is_api_key_invalid:
        _LOGGER.debug("API key has previously been marked as invalid - skipping refresh")
        raise AuthenticationException("API key has previously been marked as invalid - skipping refresh", [])

      # Check that our token wasn't refreshed while waiting for the lock
      if self._graphql_expiration is not None and (self._graphql_expiration - timedelta(minutes=5)) > now():
        return

      if self._token_retrieval_cooldown_until is not None and self._token_retrieval_cooldown_until > now():
        msg = f"Token retrieval is in cooldown until {self._token_retrieval_cooldown_until} after {self._token_retrieval_failures} consecutive failure(s) - skipping refresh"
        _LOGGER.debug(msg)
        raise ServerException(msg)

      if self._graphql_refresh_expiration is not None and self._graphql_refresh_expiration < now():
        _LOGGER.debug("Refresh token expired - clearing")
        self._graphql_refresh_token = None
        self._graphql_expiration = None

      try:
        try:
          await self.__async_fetch_token()
        except AuthenticationException:
          if self._graphql_refresh_token is not None:
            _LOGGER.debug("Failed to refresh auth token using refresh token, attempting to use original API key")
            self._graphql_refresh_token = None
            self._graphql_expiration = None

            try:
              await self.__async_fetch_token()
            except AuthenticationException:
              _LOGGER.error("Failed to refresh auth token using original API key")
              self._is_api_key_invalid = True
              raise
          else:
            _LOGGER.error("Failed to refresh auth token using original API key")
            self._is_api_key_invalid = True
            raise

      except TimeoutError:
        _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
        raise TimeoutException() from None
      except ServerException:
        self._token_retrieval_failures += 1
        self._token_retrieval_cooldown_until = now() + calculate_token_retrieval_cooldown(
          self._token_retrieval_failures
        )
        _LOGGER.debug(
          f"Failed to retrieve auth token {self._token_retrieval_failures} time(s) in a row - not attempting again until {self._token_retrieval_cooldown_until}"
        )
        raise

      self._token_retrieval_failures = 0
      self._token_retrieval_cooldown_until = None

  @_sanitize_api_errors
  async def __async_fetch_token(self):
    client = await self._create_client_session()
    url = f"{self._base_url}/v1/graphql/"
    payload = {
      "query": api_token_query.format(api_key=self._api_key)
      if self._graphql_refresh_token is None
      else api_token_refresh_query.format(refresh_token=self._graphql_refresh_token)
    }
    headers = {integration_context_header: "refresh-token"}
    async with client.post(url, headers=headers, json=payload) as token_response:
      token_response_body = await self.__async_read_response__(token_response, url)
      if (
        token_response_body is not None
        and "data" in token_response_body
        and "obtainKrakenToken" in token_response_body["data"]
        and token_response_body["data"]["obtainKrakenToken"] is not None
        and "token" in token_response_body["data"]["obtainKrakenToken"]
        and "refreshToken" in token_response_body["data"]["obtainKrakenToken"]
        and "refreshExpiresIn" in token_response_body["data"]["obtainKrakenToken"]
      ):
        self._graphql_token = token_response_body["data"]["obtainKrakenToken"]["token"]
        self._graphql_refresh_token = token_response_body["data"]["obtainKrakenToken"]["refreshToken"]
        self._graphql_refresh_expiration = datetime.fromtimestamp(
          token_response_body["data"]["obtainKrakenToken"]["refreshExpiresIn"], tz=timezone.utc
        )
        self._graphql_expiration = self.__decode_jwt_expiry(self._graphql_token)
      elif self._graphql_expiration is None or self._graphql_expiration < now():
        raise AuthenticationException("Failed to retrieve auth token and current token is expired", [])
      else:
        _LOGGER.error("Failed to retrieve auth token")

  def __decode_jwt_expiry(self, token: str):
    try:
      payload = token.split(".")[1]
      payload += "=" * (-len(payload) % 4)
      claims = json.loads(base64.urlsafe_b64decode(payload))

      if "exp" in claims:
        return datetime.fromtimestamp(claims["exp"], tz=timezone.utc)

      raise Exception("Failed to decode JWT expiry - no 'exp' claim found")
    except Exception:
      # Decoder exceptions can include fragments of the token payload.
      _LOGGER.debug("Failed to decode JWT expiry")
      raise ValueError("Failed to decode JWT expiry") from None

  def map_electricity_meters(self, meter_point):
    is_export = (
      (meter_point["meterPoint"]["direction"] == "EXPORT")
      if "meterPoint" in meter_point
      and "direction" in meter_point["meterPoint"]
      and meter_point["meterPoint"]["direction"] is not None
      else None
    )
    meters = list(
      map(
        lambda m: {
          "active_from": parse_date(m["activeFrom"]) if m["activeFrom"] is not None else None,
          "active_to": parse_date(m["activeTo"]) if m["activeTo"] is not None else None,
          "serial_number": m["serialNumber"],
          "is_export": is_export if is_export is not None else m["smartExportElectricityMeter"] is not None,
          "is_smart_meter": f"{m['meterType']}".startswith("S1") or f"{m['meterType']}".startswith("S2"),
          "device_id": m["smartImportElectricityMeter"]["deviceId"]
          if m["smartImportElectricityMeter"] is not None
          else None,
          "manufacturer": m["smartImportElectricityMeter"]["manufacturer"]
          if m["smartImportElectricityMeter"] is not None
          else m["smartExportElectricityMeter"]["manufacturer"]
          if m["smartExportElectricityMeter"] is not None
          else m["makeAndType"],
          "model": m["smartImportElectricityMeter"]["model"]
          if m["smartImportElectricityMeter"] is not None
          else m["smartExportElectricityMeter"]["model"]
          if m["smartExportElectricityMeter"] is not None
          else None,
          "firmware": m["smartImportElectricityMeter"]["firmwareVersion"]
          if m["smartImportElectricityMeter"] is not None
          else m["smartExportElectricityMeter"]["firmwareVersion"]
          if m["smartExportElectricityMeter"] is not None
          else None,
        },
        meter_point["meterPoint"]["meters"]
        if "meterPoint" in meter_point
        and "meters" in meter_point["meterPoint"]
        and meter_point["meterPoint"]["meters"] is not None
        else [],
      )
    )

    meters.sort(key=lambda meter: meter["active_from"], reverse=True)

    return {
      "mpan": meter_point["meterPoint"]["mpan"],
      "meters": meters,
      "agreements": list(
        map(
          lambda a: {
            "start": a["validFrom"],
            "end": a["validTo"],
            "tariff_code": a["tariff"]["tariffCode"] if "tariff" in a and "tariffCode" in a["tariff"] else None,
            "product_code": a["tariff"]["productCode"] if "tariff" in a and "productCode" in a["tariff"] else None,
          },
          meter_point["meterPoint"]["agreements"]
          if "meterPoint" in meter_point
          and "agreements" in meter_point["meterPoint"]
          and meter_point["meterPoint"]["agreements"] is not None
          else [],
        )
      ),
    }

  def map_gas_meters(self, meter_point):
    meters = list(
      map(
        lambda m: {
          "active_from": parse_date(m["activeFrom"]) if m["activeFrom"] is not None else None,
          "active_to": parse_date(m["activeTo"]) if m["activeTo"] is not None else None,
          "serial_number": m["serialNumber"],
          "consumption_units": m["consumptionUnits"],
          "is_smart_meter": m["mechanism"] == "S1" or m["mechanism"] == "S2",
          "device_id": m["smartGasMeter"]["deviceId"] if m["smartGasMeter"] is not None else None,
          "manufacturer": m["smartGasMeter"]["manufacturer"] if m["smartGasMeter"] is not None else m["modelName"],
          "model": m["smartGasMeter"]["model"] if m["smartGasMeter"] is not None else None,
          "firmware": m["smartGasMeter"]["firmwareVersion"] if m["smartGasMeter"] is not None else None,
        },
        meter_point["meterPoint"]["meters"]
        if "meterPoint" in meter_point
        and "meters" in meter_point["meterPoint"]
        and meter_point["meterPoint"]["meters"] is not None
        else [],
      )
    )

    meters.sort(key=lambda meter: meter["active_from"], reverse=True)

    return {
      "mprn": meter_point["meterPoint"]["mprn"],
      "meters": meters,
      "agreements": list(
        map(
          lambda a: {
            "start": a["validFrom"],
            "end": a["validTo"],
            "tariff_code": a["tariff"]["tariffCode"] if "tariff" in a and "tariffCode" in a["tariff"] else None,
            "product_code": a["tariff"]["productCode"] if "tariff" in a and "productCode" in a["tariff"] else None,
          },
          meter_point["meterPoint"]["agreements"]
          if "meterPoint" in meter_point
          and "agreements" in meter_point["meterPoint"]
          and meter_point["meterPoint"]["agreements"] is not None
          else [],
        )
      ),
    }

  def map_properties(self, properties):
    property_ids = []
    for property in properties:
      if "occupancyPeriods" in property and property["occupancyPeriods"] is not None:
        for period in property["occupancyPeriods"]:
          if "effectiveTo" in period and (
            period["effectiveTo"] is None or parse_datetime(period["effectiveTo"]) < now()
          ):
            property_ids.append(property["id"])
    return property_ids

  @_sanitize_api_errors
  async def async_check_headers(self):
    """Checks the headers are set correctly"""
    try:
      request_context = "test-headers"
      client = await self._create_client_session()
      url = f"http://httpbin.org/headers"
      headers = {"Authorization": f"TEST", integration_context_header: request_context}
      async with client.get(url, headers=headers) as response:
        text = await response.text()
        response_body = json.loads(text)

        integration_context_header_present = (
          integration_context_header in response_body["headers"]
          and response_body["headers"][integration_context_header] == request_context
        )
        authorization_header_present = (
          "Authorization" in response_body["headers"] and response_body["headers"]["Authorization"] == "TEST"
        )
        user_agent_header_present = (
          "User-Agent" in response_body["headers"]
          and response_body["headers"]["User-Agent"] == self._default_headers["user-agent"]
        )

        _LOGGER.debug(
          f"integration_context_header_present: {integration_context_header_present}; authorization_header_present: {authorization_header_present}; user_agent_header_present: {user_agent_header_present}"
        )

        return integration_context_header_present and authorization_header_present and user_agent_header_present

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    return None

  @_sanitize_api_errors
  async def async_get_account(self, account_id):
    """Get the user's account"""
    await self.async_refresh_token()

    try:
      request_context = "get-account"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      # Get account response
      payload = {"query": account_query.format(account_id=account_id)}
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as account_response:
        account_response_body = await self.__async_read_response__(account_response, url)

        if (
          account_response_body is not None
          and "data" in account_response_body
          and "account" in account_response_body["data"]
          and account_response_body["data"]["account"] is not None
        ):
          return {
            "id": account_id,
            "octoplus_enrolled": account_response_body["data"]["octoplusAccountInfo"]["enrollmentStatus"] == "ENROLLED"
            if "octoplusAccountInfo" in account_response_body["data"]
            and "enrollmentStatus" in account_response_body["data"]["octoplusAccountInfo"]
            else False,
            "property_ids": list(
              self.map_properties(
                account_response_body["data"]["properties"]
                if "data" in account_response_body and "properties" in account_response_body["data"]
                else []
              )
            ),
            "electricity_meter_points": list(
              map(
                self.map_electricity_meters,
                account_response_body["data"]["account"]["electricityAgreements"]
                if "electricityAgreements" in account_response_body["data"]["account"]
                and account_response_body["data"]["account"]["electricityAgreements"] is not None
                else [],
              )
            ),
            "gas_meter_points": list(
              map(
                self.map_gas_meters,
                account_response_body["data"]["account"]["gasAgreements"]
                if "gasAgreements" in account_response_body["data"]["account"]
                and account_response_body["data"]["account"]["gasAgreements"] is not None
                else [],
              )
            ),
          }
        else:
          _LOGGER.error("Failed to retrieve account")

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    return None

  @_sanitize_api_errors
  async def async_run_graphql_query(self, query: str, variables: dict | None = None, target: str = "octopus"):
    """Runs an arbitrary graphql query/mutation. This is intended to be used for debugging purposes only.

    `target` determines which graphql endpoint the query is sent to - "octopus" for the standard api, or "kraken" for the backend api.
    """
    await self.async_refresh_token()

    if target == "octopus":
      base_url = self._backend_base_url
    elif target == "kraken":
      base_url = self._base_url
    else:
      raise ValueError(f"Unknown target '{target}' - expected 'octopus' or 'kraken'")

    try:
      client = await self._create_client_session()
      url = f"{base_url}/v1/graphql/"

      payload = {"query": query}
      if variables is not None:
        payload["variables"] = variables

      headers = {"Authorization": f"{self._graphql_token}"}
      async with client.post(url, json=payload, headers=headers) as response:
        # Errors are surfaced to the caller as part of the response, rather than raised, so they can be inspected for debugging purposes
        return await self.__async_read_response__(response, url, ignore_errors=True)

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_heat_pump_ids(self, account_id: str, property_ids: list[str]):
    """Get the user's heat pump ids"""
    await self.async_refresh_token()

    try:
      request_context = "heatpump-ids"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"

      heat_pump_ids = []
      for property_id in property_ids:
        payload = {"query": backend_heat_pump_ids_query.format(account_id=account_id, property_id=property_id)}
        headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
        async with client.post(url, json=payload, headers=headers) as heat_pump_response:
          response = await self.__async_read_response__(heat_pump_response, url)

          if response is not None and "data" in response and "heatPumpControllersAtLocation" in response["data"]:
            heat_pump_ids.extend(
              list(
                map(
                  lambda controller: controller["controller"]["euid"], response["data"]["heatPumpControllersAtLocation"]
                )
              )
            )

      return heat_pump_ids

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_heat_pump_configuration_and_status(self, account_id: str, euid: str):
    """Get a heat pump configuration and status"""
    await self.async_refresh_token()

    try:
      request_context = "heatpump-configuration"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {
        "query": backend_heat_pump_status_and_config_query.format(
          account_id=account_id,
          euid=euid,
        )
      }
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as heat_pump_response:
        response = await self.__async_read_response__(heat_pump_response, url)

        if (
          response is not None
          and "data" in response
          and "heatPumpControllerConfiguration" in response["data"]
          and "heatPumpControllerStatus" in response["data"]
          and "heatPumpLifetimePerformance" in response["data"]
          and "heatPumpLivePerformance" in response["data"]
        ):
          return HeatPumpResponse.model_validate(response["data"])

      return None

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_set_heat_pump_hush_mode(self, account_id: str, euid: str, is_enabled: bool):
    """Get a heat pump configuration and status"""
    await self.async_refresh_token()

    try:
      request_context = "heatpump-hush-mode"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {
        "query": backend_heat_pump_set_hush_mode_mutation.format(
          account_id=account_id, euid=euid, is_enabled=str(is_enabled).lower()
        )
      }
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as heat_pump_response:
        await self.__async_read_response__(heat_pump_response, url)

      return None

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_set_heat_pump_flow_temp_config(
    self,
    account_id: str,
    euid: str,
    weather_comp_enabled: bool,
    weather_comp_min_temperature: float,
    weather_comp_max_temperature: float,
    fixed_flow_temperature: float,
  ):
    """Sets the flow temperature for a given heat pump zone"""
    await self.async_refresh_token()

    try:
      request_context = "set-heatpump-flow-temp"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      query = backend_heat_pump_update_flow_temp_config_mutation.format(
        account_id=account_id,
        euid=euid,
        weather_comp_enabled=str(weather_comp_enabled).lower(),
        weather_comp_min_temperature=weather_comp_min_temperature,
        weather_comp_max_temperature=weather_comp_max_temperature,
        fixed_flow_temperature=fixed_flow_temperature,
      )
      payload = {"query": query}
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as heat_pump_response:
        await self.__async_read_response__(heat_pump_response, url)

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_set_heat_pump_zone_mode(
    self, account_id: str, euid: str, zone_id: str, zone_mode: str, target_temperature: float | None
  ):
    """Sets the mode for a given heat pump zone"""
    await self.async_refresh_token()

    try:
      request_context = "set-heatpump-mode"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      query = (
        backend_heat_pump_set_zone_mode_with_setpoint_mutation.format(
          account_id=account_id, euid=euid, zone_id=zone_id, zone_mode=zone_mode, target_temperature=target_temperature
        )
        if target_temperature is not None
        else backend_heat_pump_set_zone_mode_without_setpoint_mutation.format(
          account_id=account_id, euid=euid, zone_id=zone_id, zone_mode=zone_mode
        )
      )
      payload = {"query": query}
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as heat_pump_response:
        await self.__async_read_response__(heat_pump_response, url)

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_boost_heat_pump_zone(
    self, account_id: str, euid: str, zone_id: str, end_datetime: datetime, target_temperature: float
  ):
    """Boost a given heat pump zone"""
    await self.async_refresh_token()

    try:
      request_context = "set-heatpump-boost"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      query = backend_heat_pump_boost_zone_mutation.format(
        account_id=account_id,
        euid=euid,
        zone_id=zone_id,
        end_at=end_datetime.isoformat(sep="T"),
        target_temperature=target_temperature,
      )
      payload = {"query": query}
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as heat_pump_response:
        await self.__async_read_response__(heat_pump_response, url)

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_saving_sessions(self, account_id: str) -> SavingSessionsResponse | None:
    """Get the user's seasons savings"""
    await self.async_refresh_token()

    try:
      request_context = "saving-sessions"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {"query": backend_octoplus_saving_session_query.format(account_id=account_id)}
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as account_response:
        response_body = await self.__async_read_response__(account_response, url)

        if response_body is not None and "data" in response_body:
          available_power_down_events = []
          available_power_up_events = []
          joined_power_down_events = []
          joined_power_up_events = []

          for ev in response_body["data"]["savingSessions"]["events"]:
            saving_session_event = SavingSession(
              ev["id"],
              ev["code"],
              as_utc(parse_datetime(ev["startAt"])),
              as_utc(parse_datetime(ev["endAt"])),
              ev["rewardPerKwhInOctoPoints"],
              list(map(lambda gsp: f"{gsp['regionId']}", ev["targetRegion"]))
              if "targetRegion" in ev and ev["targetRegion"] is not None
              else None,
              ev["capacityStatus"],
              _parse_response_number(int, ev["tokenCost"])
              if "tokenCost" in ev and ev["tokenCost"] is not None
              else None,
            )
            if ev["eventType"] in power_down_event_types:
              available_power_down_events.append(saving_session_event)
            elif ev["eventType"] in power_up_event_types and saving_session_event.availability is not None:
              available_power_up_events.append(saving_session_event)

          for ev in response_body["data"]["savingSessions"]["account"]["joinedEvents"]:
            saving_session_event = SavingSession(
              ev["eventId"],
              None,
              as_utc(parse_datetime(ev["startAt"])),
              as_utc(parse_datetime(ev["endAt"])),
              ev["rewardGivenInOctoPoints"],
              None,
              None,
            )
            if ev["eventType"] in power_down_event_types:
              joined_power_down_events.append(saving_session_event)
            elif ev["eventType"] in power_up_event_types:
              joined_power_up_events.append(saving_session_event)

          return SavingSessionsResponse(
            available_power_down_events,
            joined_power_down_events,
            available_power_up_events,
            joined_power_up_events,
            f"{response_body['data']['savingSessions']['account']['signedUpMeterPoint']['regionId']}"
            if "signedUpMeterPoint" in response_body["data"]["savingSessions"]["account"]
            and response_body["data"]["savingSessions"]["account"]["signedUpMeterPoint"] is not None
            and "regionId" in response_body["data"]["savingSessions"]["account"]["signedUpMeterPoint"]
            else None,
            _parse_response_number(int, response_body["data"]["savingSessions"]["account"]["tokenBalance"]),
          )
        else:
          _LOGGER.error("Failed to retrieve saving sessions")
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    return None

  @_sanitize_api_errors
  async def async_get_free_electricity_sessions(self, account_id: str) -> FreeElectricitySessionsResponse | None:
    """Get the user's free electricity sessions"""

    try:
      request_context = "free-electricity-sessions"
      client = await self._create_client_session()
      url = f"https://oe-api.davidskendall.co.uk/free_electricity.json"
      payload = {}
      headers = {integration_context_header: request_context}
      async with client.get(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)

        if response_body is not None and "data" in response_body:
          sessions = []
          for item in response_body["data"]:
            if "is_test" in item and item["is_test"] == True:
              continue

            sessions.append(
              FreeElectricitySession(
                item["id"], item["code"], as_utc(parse_datetime(item["start"])), as_utc(parse_datetime(item["end"]))
              )
            )

          return FreeElectricitySessionsResponse(sessions)
        else:
          _LOGGER.error("Failed to retrieve free electricity sessions")
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    return None

  @_sanitize_api_errors
  async def async_get_octoplus_scratchcard(self, account_id: str) -> OctoplusScratchcardResponse:
    """Get the account's active Octoplus scratchcard data."""
    await self.async_refresh_token()

    try:
      request_context = "octoplus-scratchcard"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {
        "query": octoplus_scratchcard_query,
        "variables": {"accountNumber": account_id},
      }
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
        data = response_body.get("data") if response_body is not None else None
        scratchcard_data = data.get("octoplusActiveScratchcardData") if data is not None else None
        if scratchcard_data is not None and "activeSession" in scratchcard_data and "scratchcard" in scratchcard_data:
          return OctoplusScratchcardResponse.model_validate(scratchcard_data)
        raise RequestException("Failed to retrieve Octoplus scratchcard data", [])
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_account_balance(self, account_id: str) -> AccountBalanceResponse:
    """Get the account's balance in pence (positive is in credit, negative is in debit)."""
    await self.async_refresh_token()

    try:
      request_context = "account-balance"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": account_balance_query,
        "variables": {"accountNumber": account_id, "transactionsToRetrieve": ACCOUNT_BALANCE_TRANSACTIONS_TO_RETRIEVE},
      }
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
        data = response_body.get("data") if response_body is not None else None
        account_data = data.get("account") if data is not None else None
        if account_data is not None and "balance" in account_data:
          return AccountBalanceResponse.model_validate(account_data)
        raise RequestException("Failed to retrieve account balance", [])
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_octoplus_points(self):
    """Get the user's octoplus points"""
    await self.async_refresh_token()

    try:
      request_context = "octoplus-points"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      # Get account response
      payload = {"query": octoplus_points_query}
      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as account_response:
        response_body = await self.__async_read_response__(account_response, url)

        if (
          response_body is not None
          and "data" in response_body
          and "loyaltyPointLedgers" in response_body["data"]
          and len(response_body["data"]["loyaltyPointLedgers"]) > 0
        ):
          return _parse_response_number(int, response_body["data"]["loyaltyPointLedgers"][0]["balanceCarriedForward"])
        else:
          _LOGGER.error("Failed to retrieve octopoints")

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    return None

  @_sanitize_api_errors
  async def async_redeem_weekend_happy_hour(self, account_id: str, event_code: str) -> JoinSavingSessionResponse:
    """Redeem a weekend happy hour"""
    await self.async_refresh_token()

    try:
      request_context = "redeem-weekend-happy-hour"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {
        "query": backend_redeem_weekend_happy_hour_mutation.format(account_id=account_id, event_code=event_code)
      }
      headers = {"Authorization": self._graphql_token, integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as join_response:
        try:
          await self.__async_read_response__(join_response, url)
          return JoinSavingSessionResponse(True, [])
        except RequestException as e:
          _LOGGER.info(e)
          return JoinSavingSessionResponse(False, e.errors)

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_join_octoplus_saving_session(self, account_id: str, event_code: str) -> JoinSavingSessionResponse:
    """Join a saving session"""
    await self.async_refresh_token()

    try:
      request_context = "join-saving-session"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {
        "query": backend_octoplus_saving_session_join_mutation.format(account_id=account_id, event_code=event_code)
      }
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as join_response:
        try:
          await self.__async_read_response__(join_response, url)
          return JoinSavingSessionResponse(True, [])
        except RequestException as e:
          _LOGGER.info(e)
          return JoinSavingSessionResponse(False, e.errors)

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_redeem_octoplus_points_into_account_credit(
    self, account_id: str, points_to_redeem: int
  ) -> RedeemOctoplusPointsResponse:
    """Redeem octoplus points"""
    await self.async_refresh_token()

    try:
      request_context = "redeem-octoplus-points"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": redeem_octoplus_points_account_credit_mutation.format(account_id=account_id, points=points_to_redeem)
      }
      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as redemption_response:
        try:
          await self.__async_read_response__(redemption_response, url)
          return RedeemOctoplusPointsResponse(True, [])
        except RequestException as e:
          return RedeemOctoplusPointsResponse(False, e.errors)

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_smart_meter_consumption(self, device_id: str, period_from: datetime, period_to: datetime):
    """Get the user's smart meter consumption"""
    await self.async_refresh_token()

    try:
      request_context = "home-mini-consumption"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"

      payload = {
        "query": live_consumption_query.format(
          device_id=device_id,
          period_from=period_from.strftime("%Y-%m-%dT%H:%M:%S%z"),
          period_to=period_to.strftime("%Y-%m-%dT%H:%M:%S%z"),
        )
      }
      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as live_consumption_response:
        response_body = await self.__async_read_response__(live_consumption_response, url)

        if (
          response_body is not None
          and "data" in response_body
          and "smartMeterTelemetry" in response_body["data"]
          and response_body["data"]["smartMeterTelemetry"] is not None
          and len(response_body["data"]["smartMeterTelemetry"]) > 0
        ):
          return list(
            map(
              lambda mp: {
                "total_consumption": _parse_response_number(float, mp["consumption"]) / 1000
                if "consumption" in mp and mp["consumption"] is not None
                else None,
                "total_export": _parse_response_number(float, mp["export"]) / 1000
                if "export" in mp and mp["export"] is not None
                else None,
                "consumption": _parse_response_number(float, mp["consumptionDelta"]) / 1000
                if "consumptionDelta" in mp and mp["consumptionDelta"] is not None
                else 0,
                "demand": _parse_response_number(float, mp["demand"])
                if "demand" in mp and mp["demand"] is not None
                else None,
                "start": parse_datetime(mp["readAt"]),
                "end": parse_datetime(mp["readAt"]) + timedelta(minutes=30),
              },
              response_body["data"]["smartMeterTelemetry"],
            )
          )
        else:
          _LOGGER.debug("Failed to retrieve smart meter consumption data")

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    return None

  @_sanitize_api_errors
  async def async_get_electricity_standard_rates(
    self, product_code: str, tariff_code: str, period_from: datetime, period_to: datetime
  ):
    """Get the current standard rates"""
    results = []

    try:
      request_context = "electricity-rates"
      client = await self._create_client_session()
      auth = aiohttp.BasicAuth(self._api_key, "")
      page = 1
      has_more_rates = True
      while has_more_rates:
        url = f"{self._base_url}/v1/products/{product_code}/electricity-tariffs/{tariff_code}/standard-unit-rates?period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&page={page}"
        headers = {integration_context_header: request_context}
        async with client.get(url, auth=auth, headers=headers) as response:
          data = await self.__async_read_response__(response, url)
          if data is None:
            return None
          else:
            results = results + rates_to_thirty_minute_increments(
              data, period_from, period_to, tariff_code, self._electricity_price_cap, self._favour_direct_debit_rates
            )
            has_more_rates = "next" in data and data["next"] is not None
            if has_more_rates:
              page = page + 1

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    results.sort(key=get_start)
    return results

  @_sanitize_api_errors
  async def async_get_electricity_day_night_rates(
    self, product_code: str, tariff_code: str, is_smart_meter: bool | None, period_from: datetime, period_to: datetime
  ):
    """Get the current day and night rates"""
    results = []

    try:
      request_context = "electricity-rates"
      client = await self._create_client_session()
      auth = aiohttp.BasicAuth(self._api_key, "")
      url = f"{self._base_url}/v1/products/{product_code}/electricity-tariffs/{tariff_code}/day-unit-rates?period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}"
      headers = {integration_context_header: request_context}
      async with client.get(url, auth=auth, headers=headers) as response:
        data = await self.__async_read_response__(response, url)
        if data is None:
          return None
        else:
          # Normalise the rates to be in 30 minute increments and remove any rates that fall outside of our day period
          day_rates = rates_to_thirty_minute_increments(
            data, period_from, period_to, tariff_code, self._electricity_price_cap, self._favour_direct_debit_rates
          )
          for rate in day_rates:
            if self.__is_night_rate(rate, is_smart_meter, product_code) == False:
              results.append(rate)

      url = f"{self._base_url}/v1/products/{product_code}/electricity-tariffs/{tariff_code}/night-unit-rates?period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}"
      async with client.get(url, auth=auth, headers=headers) as response:
        data = await self.__async_read_response__(response, url)
        if data is None:
          return None

        # Normalise the rates to be in 30 minute increments and remove any rates that fall outside of our night period
        night_rates = rates_to_thirty_minute_increments(
          data, period_from, period_to, tariff_code, self._electricity_price_cap, self._favour_direct_debit_rates
        )
        for rate in night_rates:
          if self.__is_night_rate(rate, is_smart_meter, product_code) == True:
            results.append(rate)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

    # Because we retrieve our day and night periods separately over a 2 day period, we need to sort our rates
    results.sort(key=get_start)

    return results

  @_sanitize_api_errors
  async def async_get_electricity_rates(
    self, product_code: str, tariff_code: str, is_smart_meter: bool | None, period_from: datetime, period_to: datetime
  ):
    """Get the current rates"""

    rate_links = await self._async_get_tariff_code_rate_links(product_code, tariff_code)
    if rate_links is not None:
      results = []

      for rate_link in rate_links:
        try:
          request_context = "electricity-rates"
          client = await self._create_client_session()
          auth = aiohttp.BasicAuth(self._api_key, "")
          page = 1
          has_more_rates = True
          while has_more_rates:
            url = f"{rate_link}?period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&page={page}"
            headers = {integration_context_header: request_context}
            async with client.get(url, auth=auth, headers=headers) as response:
              data = await self.__async_read_response__(response, url)
              if data is None:
                return None
              else:
                thirty_minute_rates = rates_to_thirty_minute_increments(
                  data,
                  period_from,
                  period_to,
                  tariff_code,
                  self._electricity_price_cap,
                  self._favour_direct_debit_rates,
                )
                for rate in thirty_minute_rates:
                  is_night_rate = self.__is_night_rate(rate, is_smart_meter, product_code)
                  if (
                    ("day-unit-rates" not in rate_link and "night-unit-rates" not in rate_link)
                    or (is_night_rate == True and "night-unit-rates" in rate_link)
                    or (is_night_rate == False and "day-unit-rates" in rate_link)
                  ):
                    results.append(rate)
                has_more_rates = "next" in data and data["next"] is not None
                if has_more_rates:
                  page = page + 1

        except TimeoutError:
          _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
          raise TimeoutException() from None

      results.sort(key=get_start)
      return results

    _LOGGER.debug(
      f"Failed to retrieve rate links for tariff code: {tariff_code}; product code: {product_code}. Falling back to old way of determining tariffs"
    )

    if is_day_night_tariff(tariff_code):
      return await self.async_get_electricity_day_night_rates(
        product_code, tariff_code, is_smart_meter, period_from, period_to
      )
    else:
      return await self.async_get_electricity_standard_rates(product_code, tariff_code, period_from, period_to)

  @_sanitize_api_errors
  async def async_get_electricity_consumption(
    self,
    mpan: str,
    serial_number: str,
    period_from: datetime | None = None,
    period_to: datetime | None = None,
    page_size: int | None = None,
  ):
    """Get the current electricity consumption"""

    try:
      request_context = "electricity-consumption"
      client = await self._create_client_session()
      auth = aiohttp.BasicAuth(self._api_key, "")

      query_params = []
      if period_from is not None:
        query_params.append(f"period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")

      if period_to is not None:
        query_params.append(f"period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")

      if page_size is not None:
        query_params.append(f"page_size={page_size}")

      query_string = "&".join(query_params)

      url = f"{self._base_url}/v1/electricity-meter-points/{mpan}/meters/{serial_number}/consumption{f'?{query_string}' if len(query_string) > 0 else ''}"
      headers = {integration_context_header: request_context}
      async with client.get(url, auth=auth, headers=headers) as response:
        data = await self.__async_read_response__(response, url)
        if data is not None and "results" in data:
          data = data["results"]
          results = []
          for item in data:
            item = self.__process_consumption(item)

            # For some reason, the end point sometimes returns slightly more data than we requested, so we need to filter out the results
            if (period_from is None or as_utc(item["start"]) >= period_from) and (
              period_to is None or as_utc(item["end"]) <= period_to
            ):
              results.append(item)
            else:
              _LOGGER.debug("Skipping electricity consumption item outside requested scope")

          results.sort(key=self.__get_interval_end)
          return results

        return None

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_gas_rates(self, product_code: str, tariff_code: str, period_from: datetime, period_to: datetime):
    """Get the gas rates"""
    results = []

    try:
      request_context = "gas-rates"
      client = await self._create_client_session()
      auth = aiohttp.BasicAuth(self._api_key, "")
      url = f"{self._base_url}/v1/products/{product_code}/gas-tariffs/{tariff_code}/standard-unit-rates?period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}"
      headers = {integration_context_header: request_context}
      async with client.get(url, auth=auth, headers=headers) as response:
        data = await self.__async_read_response__(response, url)
        if data is None:
          return None
        else:
          results = rates_to_thirty_minute_increments(
            data, period_from, period_to, tariff_code, self._gas_price_cap, self._favour_direct_debit_rates
          )

      return results

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_gas_consumption(
    self,
    mprn: str,
    serial_number: str,
    period_from: datetime | None = None,
    period_to: datetime | None = None,
    page_size: int | None = None,
  ):
    """Get the current gas rates"""

    try:
      request_context = "gas-consumption"
      client = await self._create_client_session()
      auth = aiohttp.BasicAuth(self._api_key, "")

      query_params = []
      if period_from is not None:
        query_params.append(f"period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")

      if period_to is not None:
        query_params.append(f"period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")

      if page_size is not None:
        query_params.append(f"page_size={page_size}")

      query_string = "&".join(query_params)

      url = f"{self._base_url}/v1/gas-meter-points/{mprn}/meters/{serial_number}/consumption{f'?{query_string}' if len(query_string) > 0 else ''}"
      headers = {integration_context_header: request_context}
      async with client.get(url, auth=auth, headers=headers) as response:
        data = await self.__async_read_response__(response, url)
        if data is not None and "results" in data:
          data = data["results"]
          results = []
          for item in data:
            item = self.__process_consumption(item)

            # For some reason, the end point sometimes returns slightly more data than we requested, so we need to filter out the results
            if (period_from is None or as_utc(item["start"]) >= period_from) and (
              period_to is None or as_utc(item["end"]) <= period_to
            ):
              results.append(item)
            else:
              _LOGGER.debug("Skipping gas consumption item outside requested scope")

          results.sort(key=self.__get_interval_end)
          return results

        return None
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  def _get_rate_links(self, links: list):
    result = []
    for link in links:
      if (
        "rel" in link
        and link["rel"] in ["standard_unit_rates", "day_unit_rates", "night_unit_rates"]
        and link["href"] is not None
      ):
        result.append(link["href"])

    return result

  def _get_rate_links_for_code(self, tariff: dict):
    links = []
    code = None
    if "direct_debit_monthly" in tariff and "links" in tariff["direct_debit_monthly"]:
      code = tariff["direct_debit_monthly"]["code"]
      links.extend(self._get_rate_links(tariff["direct_debit_monthly"]["links"]))
    elif "varying" in tariff and "links" in tariff["varying"]:
      code = tariff["varying"]["code"]
      links.extend(self._get_rate_links(tariff["varying"]["links"]))

    return (code, links)

  @_sanitize_api_errors
  async def _async_get_tariff_code_rate_links(self, product_code: str, tariff_code: str) -> list[str] | None:
    async with self._tariff_link_lock:
      if tariff_code in self._tariff_links_cache:
        _LOGGER.debug(f"Found cached rate links for tariff code: {tariff_code}")
        return self._tariff_links_cache[tariff_code]

      try:
        request_context = "get-product-info"
        client = await self._create_client_session()
        auth = aiohttp.BasicAuth(self._api_key, "")
        url = f"{self._base_url}/v1/products/{product_code}"
        headers = {integration_context_header: request_context}
        async with client.get(url, auth=auth, headers=headers) as response:
          result = await self.__async_read_response__(response, url)

          if result is not None:
            if "single_register_electricity_tariffs" in result:
              for tariff in result["single_register_electricity_tariffs"]:
                (code, links) = self._get_rate_links_for_code(result["single_register_electricity_tariffs"][tariff])
                if code is not None:
                  self._tariff_links_cache[code] = links

            if "dual_register_electricity_tariffs" in result:
              for tariff in result["dual_register_electricity_tariffs"]:
                (code, links) = self._get_rate_links_for_code(result["dual_register_electricity_tariffs"][tariff])
                if code is not None:
                  self._tariff_links_cache[code] = links

            if "four_rate_ev_electricity_tariffs" in result:
              for tariff in result["four_rate_ev_electricity_tariffs"]:
                (code, links) = self._get_rate_links_for_code(result["four_rate_ev_electricity_tariffs"][tariff])
                if code is not None:
                  self._tariff_links_cache[code] = links

            return self._tariff_links_cache[tariff_code] if tariff_code in self._tariff_links_cache else None
      except TimeoutError:
        _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
        raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_product(self, product_code: str):
    """Get all products"""

    async with self._tariff_link_lock:
      try:
        request_context = "get-product-info"
        client = await self._create_client_session()
        auth = aiohttp.BasicAuth(self._api_key, "")
        url = f"{self._base_url}/v1/products/{product_code}"
        headers = {integration_context_header: request_context}
        async with client.get(url, auth=auth, headers=headers) as response:
          result = await self.__async_read_response__(response, url)
          return result
      except TimeoutError:
        _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
        raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_electricity_standing_charge(
    self, product_code: str, tariff_code: str, period_from: datetime, period_to: datetime
  ):
    """Get the electricity standing charges"""
    result = None

    try:
      request_context = "electricity-standing-charge"
      client = await self._create_client_session()
      auth = aiohttp.BasicAuth(self._api_key, "")
      url = f"{self._base_url}/v1/products/{product_code}/electricity-tariffs/{tariff_code}/standing-charges?period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}"
      headers = {integration_context_header: request_context}
      async with client.get(url, auth=auth, headers=headers) as response:
        data = await self.__async_read_response__(response, url)
        if data is not None and "results" in data and len(data["results"]) > 0:
          result = get_standing_charge(data["results"], tariff_code, self._favour_direct_debit_rates)

      return result
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_gas_standing_charge(
    self, product_code: str, tariff_code: str, period_from: datetime, period_to: datetime
  ):
    """Get the gas standing charges"""
    result = None

    try:
      request_context = "gas-standing-charge"
      client = await self._create_client_session()
      auth = aiohttp.BasicAuth(self._api_key, "")
      url = f"{self._base_url}/v1/products/{product_code}/gas-tariffs/{tariff_code}/standing-charges?period_from={period_from.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}&period_to={period_to.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}"
      headers = {integration_context_header: request_context}
      async with client.get(url, auth=auth, headers=headers) as response:
        data = await self.__async_read_response__(response, url)
        if data is not None and "results" in data and len(data["results"]) > 0:
          result = get_standing_charge(data["results"], tariff_code, self._favour_direct_debit_rates)

      return result
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_intelligent_dispatches(self, account_id: str, device_id: str):
    """Get the user's intelligent dispatches"""
    await self.async_refresh_token()

    try:
      request_context = "intelligent-dispatches"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {"query": intelligent_dispatches_query.format(account_id=account_id, device_id=device_id)}
      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url, accepted_error_codes=["KT-CT-4340"])

        current_state = None
        state_of_charge = None
        if response_body is not None and "data" in response_body and "devices" in response_body["data"]:
          for device in response_body["data"]["devices"]:
            if device["id"] == device_id:
              current_state = device["status"]["currentState"]
              if "stateOfCharge" in device["status"] and device["status"]["stateOfCharge"] is not None:
                state_of_charge = DecimalReading.model_validate(device["status"]["stateOfCharge"])

        if response_body is not None and "data" in response_body:
          planned_dispatches = list(
            map(
              lambda ev: IntelligentDispatchItem(
                as_utc(parse_datetime(ev["start"])),
                as_utc(parse_datetime(ev["end"])),
                _parse_response_number(float, ev["energyAddedKwh"])
                if "energyAddedKwh" in ev and ev["energyAddedKwh"] is not None
                else None,
                ev["type"] if "type" in ev else None,
                None,
              ),
              response_body["data"]["flexPlannedDispatches"]
              if "flexPlannedDispatches" in response_body["data"]
              and response_body["data"]["flexPlannedDispatches"] is not None
              else [],
            )
          )

          completed_dispatches = list(
            map(
              lambda ev: IntelligentDispatchItem(
                as_utc(parse_datetime(ev["start"])),
                as_utc(parse_datetime(ev["end"])),
                _parse_response_number(float, ev["delta"]) if "delta" in ev and ev["delta"] is not None else None,
                ev["meta"]["source"] if "meta" in ev and "source" in ev["meta"] else None,
                ev["meta"]["location"] if "meta" in ev and "location" in ev["meta"] else None,
              ),
              response_body["data"]["completedDispatches"]
              if "completedDispatches" in response_body["data"]
              and response_body["data"]["completedDispatches"] is not None
              else [],
            )
          )

          planned_dispatches.sort(key=lambda x: x.start)
          completed_dispatches.sort(key=lambda x: x.start)

          return IntelligentDispatches(
            current_state, planned_dispatches, completed_dispatches, state_of_charge=state_of_charge
          )
        else:
          _LOGGER.error("Failed to retrieve intelligent dispatches")

      return None
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_intelligent_settings(self, account_id: str, device_id: str):
    """Get the user's intelligent settings"""
    await self.async_refresh_token()

    try:
      request_context = "intelligent-settings"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {"query": intelligent_settings_query.format(account_id=account_id, device_id=device_id)}
      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)

        if response_body is not None and "data" in response_body and "devices" in response_body["data"]:
          devices = list(response_body["data"]["devices"])
          if len(devices) == 1:
            return IntelligentDeviceSettings.model_validate(devices[0])
        else:
          _LOGGER.error("Failed to retrieve intelligent settings")

      return None

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  def __ready_time_to_time__(self, time_str: str) -> time:
    if time_str is not None:
      try:
        parts = time_str.split(":")
        if len(parts) != 3:
          raise ValueError()
        return time(int(parts[0]), int(parts[1]), int(parts[2]))
      except ValueError:
        raise RequestException("Invalid intelligent ready time", ["INVALID_TIME"]) from None

    return None

  @_sanitize_api_errors
  async def async_update_intelligent_car_target_percentage(
    self, account_id: str, device_id: str, target_percentage: int
  ):
    """Update a user's intelligent car target percentage"""
    await self.async_refresh_token()

    settings = await self.async_get_intelligent_settings(account_id, device_id)
    if settings is None:
      raise Exception("Failed to retrieve intelligent settings")

    new_schedules = []
    for schedule in settings.preferences.schedules:
      schedule.max = target_percentage
      new_schedules.append(schedule)

    try:
      request_context = "set-intelligent-target-perc"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": intelligent_settings_mutation.format(
          device_id=device_id, schedules=self.__intelligent_settings_schedules__(new_schedules)
        )
      }

      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_update_intelligent_car_target_time(
    self,
    account_id: str,
    device_id: str,
    target_time: time,
  ):
    """Update a user's intelligent car target time"""
    await self.async_refresh_token()

    settings = await self.async_get_intelligent_settings(account_id, device_id)
    if settings is None:
      raise Exception("Failed to retrieve intelligent settings")

    new_schedules = []
    for schedule in settings.preferences.schedules:
      schedule.time = target_time
      new_schedules.append(schedule)

    try:
      request_context = "set-intelligent-target-time"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": intelligent_settings_mutation.format(
          device_id=device_id, schedules=self.__intelligent_settings_schedules__(new_schedules)
        )
      }

      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  def __intelligent_settings_schedules__(self, schedules: List[IntelligentDeviceSettingPreferenceSchedule]) -> str:
    return ", ".join(
      list(
        map(
          lambda schedule: intelligent_settings_mutation_schedule.format(
            day_of_week=schedule.dayOfWeek, target_percentage=schedule.max, target_time=schedule.time.strftime("%H:%M")
          ),
          schedules,
        )
      )
    )

  @_sanitize_api_errors
  async def async_turn_on_intelligent_bump_charge(
    self,
    device_id: str,
  ):
    """Turn on an intelligent bump charge"""
    await self.async_refresh_token()

    try:
      request_context = "set-intelligent-bump"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": intelligent_turn_on_bump_charge_mutation.format(
          device_id=device_id,
        )
      }

      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_turn_off_intelligent_bump_charge(
    self,
    device_id: str,
  ):
    """Turn off an intelligent bump charge"""
    await self.async_refresh_token()

    try:
      request_context = "set-intelligent-bump"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": intelligent_turn_off_bump_charge_mutation.format(
          device_id=device_id,
        )
      }

      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_turn_on_intelligent_smart_charge(
    self,
    device_id: str,
  ):
    """Turn on an intelligent smart charge"""
    await self.async_refresh_token()

    try:
      request_context = "set-intelligent-smart"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": intelligent_turn_on_smart_charge_mutation.format(
          device_id=device_id,
        )
      }

      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_turn_off_intelligent_smart_charge(
    self,
    device_id: str,
  ):
    """Turn off an intelligent smart charge"""
    await self.async_refresh_token()

    try:
      request_context = "set-intelligent-smart"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": intelligent_turn_off_smart_charge_mutation.format(
          device_id=device_id,
        )
      }

      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_set_intelligent_charging_duration_capped(
    self,
    device_id: str,
    is_enabled: bool,
  ):
    """Enable or disable the charging duration cap for an intelligent device"""
    await self.async_refresh_token()

    try:
      request_context = "set-intelligent-charging-duration-capped"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {
        "query": intelligent_set_charging_duration_capped_mutation.format(
          device_id=device_id,
          enabled=str(is_enabled).lower(),
        )
      }

      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)
    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_intelligent_devices(self, account_id: str) -> list[IntelligentDevice]:
    """Get the user's intelligent device"""
    await self.async_refresh_token()

    try:
      request_context = "get-intelligent-device"
      client = await self._create_client_session()
      url = f"{self._base_url}/v1/graphql/"
      payload = {"query": intelligent_device_query.format(account_id=account_id)}
      headers = {"Authorization": f"JWT {self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)

        result = []
        if response_body is not None and "data" in response_body and "devices" in response_body["data"]:
          devices: list = response_body["data"]["devices"]

          for device in devices:
            if (
              device["deviceType"] != "ELECTRIC_VEHICLES"
              or device["status"]["currentState"] in non_live_intelligent_device_states
            ):
              continue

            make = device["make"]
            model = device["model"]
            vehicleBatterySizeInKwh = None
            chargePointPowerInKw = None
            device_type = device["__typename"]
            is_charger = device["__typename"] == "SmartFlexChargePoint"

            if device_type == "SmartFlexChargePoint":
              if (
                "chargePointVariants" in response_body["data"]
                and response_body["data"]["chargePointVariants"] is not None
              ):
                for charger in response_body["data"]["chargePointVariants"]:
                  if charger["make"] == make:
                    if "models" in charger and charger["models"] is not None:
                      for charger_model in charger["models"]:
                        if charger_model["model"] == model:
                          chargePointPowerInKw = (
                            _parse_response_number(float, charger_model["powerInKw"])
                            if "powerInKw" in charger_model and charger_model["powerInKw"] is not None
                            else 0
                          )
                          break

                    break
            elif device_type == "SmartFlexVehicle":
              if "electricVehicles" in response_body["data"] and response_body["data"]["electricVehicles"] is not None:
                for charger in response_body["data"]["electricVehicles"]:
                  if charger["make"] == make:
                    if "models" in charger and charger["models"] is not None:
                      for charger_model in charger["models"]:
                        if charger_model["model"] == model:
                          vehicleBatterySizeInKwh = (
                            _parse_response_number(float, charger_model["batterySize"])
                            if "batterySize" in charger_model and charger_model["batterySize"] is not None
                            else 0
                          )
                          break

                    break
            else:
              continue

            result.append(
              IntelligentDevice(
                id=device["id"],
                provider=device["provider"],
                make=make,
                model=model,
                vehicleBatterySizeInKwh=vehicleBatterySizeInKwh,
                chargePointPowerInKw=chargePointPowerInKw,
                device_type=INTELLIGENT_DEVICE_KIND_ELECTRIC_VEHICLE_CHARGERS if is_charger else device["deviceType"],
                capabilities=device["capabilities"],
              )
            )

          return result
        else:
          _LOGGER.error("Failed to retrieve intelligent device")

      return []

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_get_wheel_of_fortune_spins(self, account_id: str) -> WheelOfFortuneSpinsResponse | None:
    """Get the user's wheel of fortune spins"""
    await self.async_refresh_token()

    try:
      request_context = "wheel-of-fortune"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {"query": backend_wheel_of_fortune_query.format(account_id=account_id)}
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)

        if (
          response_body is not None
          and "data" in response_body
          and "electricity" in response_body["data"]
          and "gas" in response_body["data"]
        ):
          spins = response_body["data"]
          return WheelOfFortuneSpinsResponse(
            _parse_response_number(int, spins["electricity"]["spinsAllowed"])
            if "electricity" in spins and "spinsAllowed" in spins["electricity"]
            else 0,
            _parse_response_number(int, spins["gas"]["spinsAllowed"])
            if "gas" in spins and "spinsAllowed" in spins["gas"]
            else 0,
          )
        else:
          _LOGGER.error("Failed to retrieve wheel of fortune spins")

      return None

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  @_sanitize_api_errors
  async def async_spin_wheel_of_fortune(self, account_id: str, is_electricity: bool) -> int | None:
    """Get the user's wheel of fortune spins"""
    await self.async_refresh_token()

    try:
      request_context = "spin-wheel-of-fortune"
      client = await self._create_client_session()
      url = f"{self._backend_base_url}/v1/graphql/"
      payload = {
        "query": backend_wheel_of_fortune_mutation.format(
          account_id=account_id, fuel_type="ELECTRICITY" if is_electricity == True else "GAS"
        )
      }
      headers = {"Authorization": f"{self._graphql_token}", integration_context_header: request_context}
      async with client.post(url, json=payload, headers=headers) as response:
        response_body = await self.__async_read_response__(response, url)

        if (
          response_body is not None
          and "data" in response_body
          and response_body["data"] is not None
          and "spinWheelOfFortune" in response_body["data"]
          and response_body["data"]["spinWheelOfFortune"] is not None
        ):
          spin = response_body["data"]["spinWheelOfFortune"]
          if (
            "prize" in spin
            and spin["prize"] is not None
            and "value" in spin["prize"]
            and spin["prize"]["value"] is not None
          ):
            return _parse_response_number(int, spin["prize"]["value"])

          # The prize value is optional, so the spin can be successful without one
          return None
        else:
          _LOGGER.error("Failed to spin wheel of fortune")
          raise RequestException("Failed to spin wheel of fortune - no spin result was returned", [])

    except TimeoutError:
      _LOGGER.warning(f"Failed to connect. Timeout of {self._timeout} exceeded.")
      raise TimeoutException() from None

  def __get_interval_end(self, item):
    return (item["end"].timestamp(), item["end"].fold)

  def __is_night_rate(self, rate, is_smart_meter: bool | None, product_code: str):
    # Normally the economy seven night rate is between 12am and 7am UK time
    # https://octopus.energy/help-and-faqs/articles/what-is-an-economy-7-meter-and-tariff/
    # However, if a smart meter is being used then the times are between 12:30am and 7:30am UTC time
    # https://octopus.energy/help-and-faqs/articles/what-happens-to-my-economy-seven-e7-tariff-when-i-have-a-smart-meter-installed/

    is_intelligent_tariff = False
    for intelligent_tariff in intelligent_tariffs:
      if intelligent_tariff in product_code:
        is_intelligent_tariff = True
        break

    if is_intelligent_tariff:
      is_night_rate = self.__is_between_times(rate, "23:30:00", "05:30:00", False)
    elif is_smart_meter:
      is_night_rate = self.__is_between_times(rate, "00:30:00", "07:30:00", True)
    else:
      is_night_rate = self.__is_between_times(rate, "00:00:00", "07:00:00", False)
    return is_night_rate

  def __is_between_times(self, rate, target_from_time, target_to_time, use_utc):
    """Determines if a current rate is between two times"""
    rate_local_valid_from = as_local(rate["start"])
    rate_local_valid_to = as_local(rate["end"])

    if use_utc:
      rate_utc_valid_from = as_utc(rate["start"])
      # We need to convert our times into local time to account for BST to ensure that our rate is valid between the target times.
      from_date_time: datetime = as_local(parse_datetime(rate_utc_valid_from.strftime(f"%Y-%m-%dT{target_from_time}Z")))
      to_date_time: datetime = as_local(parse_datetime(rate_utc_valid_from.strftime(f"%Y-%m-%dT{target_to_time}Z")))
    else:
      # We need to convert our times into local time to account for BST to ensure that our rate is valid between the target times.
      # We use the rate's own UTC offset (rather than "now"'s) so this stays correct when "now" and the rate fall on different sides of a DST change.
      rate_offset = rate_local_valid_from.strftime("%z")
      from_date_time: datetime = as_local(
        parse_datetime(rate_local_valid_from.strftime(f"%Y-%m-%dT{target_from_time}{rate_offset}"))
      )
      to_date_time: datetime = as_local(
        parse_datetime(rate_local_valid_from.strftime(f"%Y-%m-%dT{target_to_time}{rate_offset}"))
      )

    if from_date_time > to_date_time:
      to_date_time = to_date_time + timedelta(days=1)

    is_valid = rate_local_valid_from >= from_date_time and rate_local_valid_from < to_date_time
    if not is_valid:
      from_date_time = from_date_time - timedelta(days=1)
      to_date_time = to_date_time - timedelta(days=1)

      is_valid = rate_local_valid_from >= from_date_time and rate_local_valid_from < to_date_time

    _LOGGER.debug(
      "is_valid: %s; from_date_time: %s; to_date_time: %s; rate_local_valid_from: %s; rate_local_valid_to: %s",
      is_valid,
      from_date_time,
      to_date_time,
      rate_local_valid_from,
      rate_local_valid_to,
    )

    return is_valid

  def __process_consumption(self, item):
    return {
      "consumption": _parse_response_number(float, item["consumption"]),
      "start": as_utc(parse_datetime(item["interval_start"])),
      "end": as_utc(parse_datetime(item["interval_end"])),
    }

  @_sanitize_api_errors
  async def __async_read_response__(self, response, url, ignore_errors=False, accepted_error_codes=[]):
    """Read response data while keeping bodies and private URLs out of diagnostics."""

    request_context = (
      response.request_info.headers[integration_context_header]
      if integration_context_header in response.request_info.headers
      else "Unknown"
    )
    context = response_context(url, request_context)

    try:
      text = await response.text()
    except UnicodeError:
      raise RequestException(
        f"Failed to decode response text ({context}); status={response.status}", ["INVALID_RESPONSE"]
      ) from None

    if response.status >= 400:
      if response.status >= 500:
        msg = f"Response received ({context}) - DO NOT REPORT - Octopus Energy server error; status={response.status}"
        _LOGGER.warning(msg)
        raise ServerException(msg)
      elif response.status in [401, 403]:
        # For some reason cloudfront errors are returning a 403 status code, so we need to check the response text to see if it is a cloudfront error or an unauthenticated request
        if response.status == 403 and "The request could not be satisfied" in text and "cloudfront" in text:
          msg = f"Response received ({context}) - DO NOT REPORT - Octopus Energy server error; status={response.status}; CloudFront error"
          _LOGGER.info(msg)
          raise ServerException(msg)
        else:
          msg = f"Response received ({context}) - Unauthenticated request; status={response.status}"
          # Reset the GraphQL token and refresh token so that we can re-authenticate on the next request
          self._graphql_token = None
          self._graphql_expiration = None
          self._graphql_refresh_token = None
          self._graphql_refresh_expiration = None
          _LOGGER.warning(msg)
          raise AuthenticationException(msg, [])
      elif response.status not in [404]:
        msg = f"Response received ({context}) - Failed to send request; status={response.status}"
        _LOGGER.warning(msg)
        raise RequestException(msg, [])

      _LOGGER.info("Response received (%s) - Unexpected response; status=%s", context, response.status)
      return None

    _LOGGER.debug("Response received (%s) - Successful response; status=%s", context, response.status)

    data_as_json = None
    try:
      data_as_json = json.loads(text)
    except json.JSONDecodeError:
      # Suppress the decoder traceback, which may expose response content.
      raise RequestException(
        f"Failed to extract response json ({context}); status={response.status}", ["INVALID_JSON"]
      ) from None

    return process_graphql_response(data_as_json, url, request_context, ignore_errors, accepted_error_codes)
