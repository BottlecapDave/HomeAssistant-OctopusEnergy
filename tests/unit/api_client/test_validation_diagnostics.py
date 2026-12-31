"""Check that external-data failures retain safe diagnostics and real failures."""

from copy import deepcopy
from datetime import datetime, timezone
import json
import logging
from typing import Any
import traceback
from unittest.mock import AsyncMock, Mock, patch

import aiohttp
import pytest
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL

from custom_components.octopus_energy.api_client import (
  AuthenticationException,
  IntelligentBoostChargeException,
  OctopusEnergyApiClient,
  RequestException,
  ServerException,
  TimeoutException,
  integration_context_header,
)
from custom_components.octopus_energy.api_client.heat_pump import HeatPumpResponse
from custom_components.octopus_energy.api_client.intelligent_dispatches import IntelligentDispatches
from custom_components.octopus_energy.api_client.intelligent_device_settings import IntelligentDeviceSettings
from custom_components.octopus_energy.api_client.scratchcard import OctoplusScratchcardResponse
from custom_components.octopus_energy.heat_pump import mock_heat_pump_status_and_configuration


PRIVATE = "SYNTHETIC-PRIVATE-SUPPLIER-VALUE-82c7"
ACCOUNT = "A-PRIVATE-ACCOUNT-73"
DEVICE = "private-device-397"
PRIVATE_URL = f"https://api.oegb-kraken.energy/v1/meters/{PRIVATE}?api_key={PRIVATE}"
START = "2026-11-06T12:00:00Z"
END = "2026-11-06T12:30:00Z"


def rendered_exception(error):
  return "\n".join(
    (
      str(error),
      repr(error),
      repr(error.args),
      repr(getattr(error, "errors", None)),
      "".join(traceback.format_exception(error)),
    )
  )


def model_case(kind):
  data: dict[str, Any]
  if kind == "heat-pump":
    data = mock_heat_pump_status_and_configuration().model_dump(mode="json")
    bad = deepcopy(data)
    bad["heatPumpControllerConfiguration"]["heatPump"]["maxWaterSetpoint"] = PRIVATE
    return (
      "async_get_heat_pump_configuration_and_status",
      (ACCOUNT, DEVICE),
      {"data": data},
      {"data": bad},
      HeatPumpResponse,
    )
  if kind == "scratchcard":
    data = {"activeSession": {"startsAt": START, "externalReference": PRIVATE}, "scratchcard": None}
    bad = deepcopy(data)
    bad["activeSession"]["startsAt"] = PRIVATE
    return (
      "async_get_octoplus_scratchcard",
      (ACCOUNT,),
      {"data": {"octoplusActiveScratchcardData": data}},
      {"data": {"octoplusActiveScratchcardData": bad}},
      OctoplusScratchcardResponse,
    )
  if kind == "state-of-charge":
    data = {
      "devices": [
        {
          "id": DEVICE,
          "status": {"currentState": "SMART_CONTROL_CAPABLE", "stateOfCharge": {"value": 57.5, "timestamp": START}},
        }
      ]
    }
    bad = deepcopy(data)
    bad["devices"][0]["status"]["stateOfCharge"]["value"] = PRIVATE
    return "async_get_intelligent_dispatches", (ACCOUNT, DEVICE), {"data": data}, {"data": bad}, IntelligentDispatches
  data = {
    "devices": [
      {
        "id": DEVICE,
        "status": {"isSuspended": False},
        "preferences": {
          "targetType": "ABSOLUTE",
          "unit": "PERCENTAGE",
          "mode": "CHARGE",
          "schedules": [],
        },
      }
    ]
  }
  bad = deepcopy(data)
  bad["devices"][0]["status"]["isSuspended"] = PRIVATE
  return "async_get_intelligent_settings", (ACCOUNT, DEVICE), {"data": data}, {"data": bad}, IntelligentDeviceSettings


def make_session(payload):
  response = Mock(status=200)
  response.request_info.headers = {integration_context_header: "intelligent-settings"}
  response.text = AsyncMock(return_value=json.dumps(payload))
  session = Mock()
  for verb in (session.post, session.get):
    verb.return_value.__aenter__ = AsyncMock(return_value=response)
    verb.return_value.__aexit__ = AsyncMock(return_value=False)
  return session, response


async def call_api(client, session, method, args):
  with patch.object(client, "async_refresh_token", AsyncMock()):
    with patch.object(client, "_create_client_session", AsyncMock(return_value=session)):
      return await getattr(client, method)(*args)


@pytest.mark.parametrize("kind", ["heat-pump", "scratchcard", "state-of-charge", "settings"])
@pytest.mark.asyncio
async def test_invalid_models_omit_supplier_input_from_normal_exception_rendering(kind, caplog):
  method, args, _valid, invalid, _model = model_case(kind)
  client = OctopusEnergyApiClient("synthetic-api-key")
  session, _response = make_session(invalid)
  with caplog.at_level(logging.WARNING):
    with pytest.raises(RequestException) as caught:
      await call_api(client, session, method, args)

  assert caught.value.errors == ["INVALID_RESPONSE"]
  assert caught.value.__suppress_context__ is True
  output = caplog.text + rendered_exception(caught.value)
  assert PRIVATE not in output
  assert ACCOUNT not in output
  assert DEVICE not in output
  assert "ValidationError" not in output


@pytest.mark.parametrize("kind", ["heat-pump", "scratchcard", "state-of-charge", "settings"])
@pytest.mark.asyncio
async def test_valid_models_still_return_typed_values(kind, caplog):
  method, args, valid, _invalid, model = model_case(kind)
  session, _response = make_session(valid)
  with caplog.at_level(logging.DEBUG):
    result = await call_api(OctopusEnergyApiClient("synthetic-api-key"), session, method, args)
  assert isinstance(result, model)
  if kind == "scratchcard":
    assert result.activeSession.externalReference == PRIVATE
    assert result.activeSession.startsAt == datetime(2026, 11, 6, 12, tzinfo=timezone.utc)
  elif kind == "state-of-charge":
    assert result.state_of_charge.value == 57.5
  elif kind == "settings":
    assert result.id == DEVICE
    assert result.status.isSuspended is False
  else:
    assert result.model_dump(mode="json") == valid["data"]
  assert PRIVATE not in caplog.text
  assert DEVICE not in caplog.text


@pytest.mark.parametrize(
  "method,args,verb",
  [
    ("async_get_intelligent_settings", (ACCOUNT, DEVICE), "post"),
    ("async_get_electricity_consumption", ("1199999999991", "private-meter-serial"), "get"),
    ("async_run_graphql_query", ("query { __typename }",), "post"),
  ],
)
@pytest.mark.parametrize("stage", ["request", "enter", "read", "exit"])
@pytest.mark.asyncio
async def test_transport_failures_do_not_expose_private_url_or_library_error(method, args, verb, stage, caplog):
  session, response = make_session({"data": {"devices": []}, "results": []})
  error = aiohttp.ClientResponseError(
    request_info=aiohttp.RequestInfo(URL(PRIVATE_URL), "GET", CIMultiDictProxy(CIMultiDict()), URL(PRIVATE_URL)),
    history=(),
    status=502,
    message=PRIVATE,
    headers=None,
  )
  if stage == "request":
    getattr(session, verb).side_effect = error
  elif stage == "enter":
    getattr(session, verb).return_value.__aenter__.side_effect = error
  elif stage == "read":
    response.text.side_effect = error
  else:
    getattr(session, verb).return_value.__aexit__.side_effect = error

  with caplog.at_level(logging.WARNING):
    with pytest.raises(RequestException) as caught:
      await call_api(OctopusEnergyApiClient("synthetic-api-key"), session, method, args)
  assert caught.value.errors == ["TRANSPORT_ERROR"]
  assert caught.value.__suppress_context__ is True
  output = caplog.text + rendered_exception(caught.value)
  assert PRIVATE not in output
  assert PRIVATE_URL not in output
  assert "ClientResponseError" not in output


@pytest.mark.parametrize(
  "error",
  [
    AuthenticationException("Authentication failed", ["OE-0103"]),
    RequestException("Request failed", ["KT-CT-0001"]),
    ServerException("Server failed"),
    IntelligentBoostChargeException("Boost failed", ["KT-CT-0001"], "Device is not at home"),
  ],
)
@pytest.mark.asyncio
async def test_existing_api_failure_classification_and_attributes_are_preserved(error):
  client = OctopusEnergyApiClient("synthetic-api-key")
  session, _response = make_session({})
  with patch.object(client, "__async_read_response__", AsyncMock(side_effect=error)):
    with pytest.raises(type(error)) as caught:
      await call_api(client, session, "async_get_intelligent_settings", (ACCOUNT, DEVICE))
  assert caught.value is error


@pytest.mark.parametrize("error", [TimeoutError(PRIVATE), aiohttp.ServerTimeoutError(PRIVATE)])
@pytest.mark.asyncio
async def test_timeout_keeps_existing_timeout_exception_without_private_cause(error, caplog):
  session, _response = make_session({})
  session.post.return_value.__aenter__.side_effect = error
  with pytest.raises(TimeoutException) as caught:
    await call_api(
      OctopusEnergyApiClient("synthetic-api-key"), session, "async_get_intelligent_settings", (ACCOUNT, DEVICE)
    )
  assert PRIVATE not in caplog.text + rendered_exception(caught.value)
  assert caught.value.__suppress_context__ is True


@pytest.mark.parametrize("error", [RuntimeError("local programming failure"), ValueError("local setup failure")])
@pytest.mark.asyncio
async def test_unrelated_programming_failures_are_not_relabelled_as_response_errors(error):
  client = OctopusEnergyApiClient("synthetic-api-key")
  with patch.object(client, "async_refresh_token", AsyncMock()):
    with patch.object(client, "_create_client_session", AsyncMock(side_effect=error)):
      with pytest.raises(type(error)) as caught:
        await client.async_get_intelligent_settings(ACCOUNT, DEVICE)
  assert caught.value is error


@pytest.mark.asyncio
async def test_explicit_graphql_debugging_still_returns_raw_error_response_to_caller(caplog):
  payload = {"errors": [{"message": PRIVATE, "extensions": {"errorCode": "KT-CT-0001"}}]}
  session, _response = make_session(payload)
  with caplog.at_level(logging.DEBUG):
    result = await call_api(
      OctopusEnergyApiClient("synthetic-api-key"), session, "async_run_graphql_query", ("query { __typename }",)
    )
  assert result == payload
  assert PRIVATE not in caplog.text


@pytest.mark.parametrize(
  "method,args,valid,invalid,expected",
  [
    (
      "async_get_octoplus_points",
      (),
      {"data": {"loyaltyPointLedgers": [{"balanceCarriedForward": "123"}]}},
      {"data": {"loyaltyPointLedgers": [{"balanceCarriedForward": PRIVATE}]}},
      123,
    ),
    (
      "async_get_electricity_consumption",
      ("1199999999991", "private-meter-serial"),
      {"results": [{"consumption": "1.25", "interval_start": START, "interval_end": END}]},
      {"results": [{"consumption": PRIVATE, "interval_start": START, "interval_end": END}]},
      1.25,
    ),
    (
      "async_get_intelligent_dispatches",
      (ACCOUNT, DEVICE),
      {"data": {"flexPlannedDispatches": [{"start": START, "end": END, "energyAddedKwh": "2.5"}]}},
      {"data": {"flexPlannedDispatches": [{"start": START, "end": END, "energyAddedKwh": PRIVATE}]}},
      2.5,
    ),
    (
      "async_get_wheel_of_fortune_spins",
      (ACCOUNT,),
      {"data": {"electricity": {"spinsAllowed": "3"}, "gas": {"spinsAllowed": "1"}}},
      {"data": {"electricity": {"spinsAllowed": PRIVATE}, "gas": {"spinsAllowed": "1"}}},
      3,
    ),
  ],
)
@pytest.mark.asyncio
async def test_supplier_numeric_values_are_parsed_without_echoing_invalid_values(
  method, args, valid, invalid, expected, caplog
):
  client = OctopusEnergyApiClient("synthetic-api-key")
  valid_session, _response = make_session(valid)
  result = await call_api(client, valid_session, method, args)
  if method == "async_get_electricity_consumption":
    assert result[0]["consumption"] == expected
  elif method == "async_get_intelligent_dispatches":
    assert result.planned[0].charge_in_kwh == expected
  elif method == "async_get_wheel_of_fortune_spins":
    assert result.electricity == expected
  else:
    assert result == expected

  invalid_session, _response = make_session(invalid)
  with caplog.at_level(logging.WARNING):
    with pytest.raises(RequestException) as caught:
      await call_api(client, invalid_session, method, args)
  assert caught.value.errors == ["INVALID_RESPONSE"]
  assert caught.value.__suppress_context__ is True
  assert PRIVATE not in caplog.text + rendered_exception(caught.value)


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [False, True])
async def test_account_balance_privacy_preserves_transaction_data(invalid, caplog):
  account = {
    "balance": 12345,
    "transactions": {
      "edges": [
        {
          "node": {
            "__typename": "Payment",
            "id": PRIVATE,
            "postedDate": "2026-11-06",
            "title": PRIVATE,
            "amount": PRIVATE if invalid else 2000,
          }
        }
      ]
    },
  }
  session, response = make_session({"data": {"account": account}})
  response.request_info.headers = {integration_context_header: "account-balance"}
  client = OctopusEnergyApiClient("synthetic-api-key")
  with caplog.at_level(logging.DEBUG):
    if invalid:
      with pytest.raises(RequestException) as caught:
        await call_api(client, session, "async_get_account_balance", (ACCOUNT,))
      assert caught.value.errors == ["INVALID_RESPONSE"]
      assert PRIVATE not in rendered_exception(caught.value)
    else:
      result = await call_api(client, session, "async_get_account_balance", (ACCOUNT,))
      assert result.balance == 12345
      assert result.transactions[0].id == PRIVATE
      assert result.transactions[0].amount == 2000
  assert "context=account-balance" in caplog.text
  assert PRIVATE not in caplog.text
  assert ACCOUNT not in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("cost", ["2", None, PRIVATE])
async def test_weekend_happy_hour_token_cost_is_parsed_without_leaking_input(cost, caplog):
  data = {
    "data": {
      "savingSessions": {
        "events": [
          {
            "id": PRIVATE,
            "code": "TEST",
            "startAt": START,
            "endAt": END,
            "rewardPerKwhInOctoPoints": 0,
            "capacityStatus": "AVAILABLE",
            "eventType": "WEEKEND_HAPPY_HOUR",
            "tokenCost": cost,
          }
        ],
        "account": {"joinedEvents": [], "tokenBalance": "4"},
      }
    }
  }
  session, response = make_session(data)
  response.request_info.headers = {integration_context_header: "saving-sessions"}
  client = OctopusEnergyApiClient("synthetic-api-key")
  with caplog.at_level(logging.DEBUG):
    if cost == PRIVATE:
      with pytest.raises(RequestException) as caught:
        await call_api(client, session, "async_get_saving_sessions", (ACCOUNT,))
      assert caught.value.errors == ["INVALID_RESPONSE"]
      assert PRIVATE not in rendered_exception(caught.value)
    else:
      result = await call_api(client, session, "async_get_saving_sessions", (ACCOUNT,))
      assert result.token_balance == 4
      assert result.available_power_up_events[0].token_cost == (int(cost) if cost is not None else None)
  assert PRIVATE not in caplog.text
  assert ACCOUNT not in caplog.text
