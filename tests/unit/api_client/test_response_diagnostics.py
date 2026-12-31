import base64
import json
import logging
import traceback
from copy import deepcopy
from datetime import datetime, time, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.octopus_energy.api_client import (
  AuthenticationException,
  IntelligentBoostChargeException,
  OctopusEnergyApiClient,
  RequestException,
  ServerException,
  integration_context_header,
  process_graphql_response,
)
from custom_components.octopus_energy.api_client.diagnostics import (
  graphql_error_codes,
  response_context,
)
from custom_components.octopus_energy.api_client.intelligent_device_settings import (
  IntelligentDeviceSettings,
)


SENSITIVE = {
  "apiKey": "sk_test_private_api_672d",
  "token": "private-access-token-369a",
  "refreshToken": "private-refresh-token-7fcb",
  "accountNumber": "A-92748136",
  "email": "private-person@example.invalid",
  "address": "82 Confidential Example Street",
  "mpan": "2198765432109",
  "mprn": "9876543210",
  "serialNumber": "PRIVATE-METER-SERIAL-73",
  "deviceId": "private-device-604f",
}
GRAPHQL_URL = "https://api.oegb-kraken.energy/v1/graphql/"
PRIVATE_URL = (
  "https://private-person@example.invalid:private-password@api.oegb-kraken.energy"
  f"/v1/electricity-meter-points/{SENSITIVE['mpan']}/meters/"
  f"{SENSITIVE['serialNumber']}/consumption?api_key={SENSITIVE['apiKey']}#private-fragment"
)


def make_response(status, body, context="get-account"):
  response = Mock(status=status)
  response.request_info.headers = {integration_context_header: context}
  response.text = AsyncMock(return_value=body)
  return response


def exception_output(error):
  return "\n".join(
    (
      str(error),
      repr(error),
      repr(error.args),
      repr(getattr(error, "errors", None)),
      "".join(traceback.format_exception(error)),
    )
  )


def assert_private_values_absent(output):
  for value in SENSITIVE.values():
    assert value not in output
  assert "private-password" not in output
  assert "private-fragment" not in output


@pytest.mark.parametrize(
  "status,body_prefix,expected_exception",
  [
    (400, "", RequestException),
    (401, "", AuthenticationException),
    (403, "", AuthenticationException),
    (403, "The request could not be satisfied cloudfront ", ServerException),
    (429, "", RequestException),
    (500, "", ServerException),
    (503, "", ServerException),
  ],
)
@pytest.mark.asyncio
async def test_http_errors_only_expose_diagnostic_metadata(status, body_prefix, expected_exception, caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  client._graphql_token = SENSITIVE["token"]
  client._graphql_refresh_token = SENSITIVE["refreshToken"]
  client._graphql_expiration = object()
  response = make_response(status, body_prefix + json.dumps(SENSITIVE))

  with caplog.at_level(logging.DEBUG):
    with pytest.raises(expected_exception) as caught:
      await client.__async_read_response__(response, PRIVATE_URL)

  assert_private_values_absent(caplog.text + exception_output(caught.value))
  assert str(status) in str(caught.value)
  assert "get-account" in str(caught.value)
  if expected_exception is AuthenticationException:
    assert client._graphql_token is None
    assert client._graphql_refresh_token is None
    assert client._graphql_expiration is None
  else:
    assert client._graphql_token == SENSITIVE["token"]
    assert client._graphql_refresh_token == SENSITIVE["refreshToken"]


@pytest.mark.asyncio
async def test_not_found_keeps_none_result_without_logging_body_or_url(caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  with caplog.at_level(logging.DEBUG):
    result = await client.__async_read_response__(make_response(404, json.dumps(SENSITIVE)), PRIVATE_URL)

  assert result is None
  assert "404" in caplog.text
  assert_private_values_absent(caplog.text)


@pytest.mark.parametrize("body", ["", "<html>" + json.dumps(SENSITIVE), json.dumps(SENSITIVE)[:-1]])
@pytest.mark.asyncio
async def test_malformed_json_omits_body_from_exception_and_formatted_traceback(body, caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  with caplog.at_level(logging.DEBUG):
    with pytest.raises(RequestException) as caught:
      await client.__async_read_response__(make_response(200, body), PRIVATE_URL)

  assert caught.value.errors == ["INVALID_JSON"]
  assert caught.value.__suppress_context__ is True
  assert "JSONDecodeError" not in exception_output(caught.value)
  assert_private_values_absent(caplog.text + exception_output(caught.value))


@pytest.mark.asyncio
async def test_response_decoding_error_omits_original_bytes_and_exception(caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  response = make_response(200, "")
  private_bytes = json.dumps(SENSITIVE).encode() + b"\xff"
  response.text.side_effect = UnicodeDecodeError("utf-8", private_bytes, 0, len(private_bytes), "private response")
  with caplog.at_level(logging.DEBUG):
    with pytest.raises(RequestException) as caught:
      await client.__async_read_response__(response, PRIVATE_URL)

  assert caught.value.errors == ["INVALID_RESPONSE"]
  assert caught.value.__suppress_context__ is True
  assert "UnicodeDecodeError" not in exception_output(caught.value)
  assert_private_values_absent(caplog.text + exception_output(caught.value))


@pytest.mark.asyncio
async def test_successful_response_preserves_payload_without_logging_it(caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  payload = {"data": deepcopy(SENSITIVE)}
  with caplog.at_level(logging.DEBUG):
    result = await client.__async_read_response__(make_response(200, json.dumps(payload)), PRIVATE_URL)

  assert result == payload
  assert "get-account" in caplog.text
  assert "200" in caplog.text
  assert_private_values_absent(caplog.text)


@pytest.mark.parametrize(
  "code,extensions,expected_exception,expected_code",
  [
    ("KT-CT-1139", {}, AuthenticationException, "KT-CT-1139"),
    ("OE-0103", {}, AuthenticationException, "OE-0103"),
    ("KT-CT-0001", {}, RequestException, "KT-CT-0001"),
    (SENSITIVE["apiKey"], {}, RequestException, "UNKNOWN"),
    (None, {}, RequestException, "UNKNOWN"),
    (
      "KT-CT-0001",
      {"boostChargeRefusalReasons": "BC_DEVICE_NOT_AT_HOME"},
      IntelligentBoostChargeException,
      "KT-CT-0001",
    ),
  ],
)
def test_graphql_errors_expose_codes_and_mapped_refusals_only(
  code, extensions, expected_exception, expected_code, caplog
):
  payload = {
    "errors": [
      {
        "message": json.dumps(SENSITIVE),
        "path": [SENSITIVE["accountNumber"], SENSITIVE["deviceId"]],
        "extensions": {**SENSITIVE, **extensions, "errorCode": code},
      }
    ]
  }
  original = deepcopy(payload)
  with caplog.at_level(logging.DEBUG):
    with pytest.raises(expected_exception) as caught:
      process_graphql_response(payload, GRAPHQL_URL, SENSITIVE["email"], False, [])

  assert caught.value.errors == [expected_code]
  assert expected_code in str(caught.value)
  if expected_exception is IntelligentBoostChargeException:
    assert caught.value.refusal_reason == "Device is not at home"
  assert payload == original
  assert_private_values_absent(caplog.text + exception_output(caught.value))


def test_accepted_and_ignored_graphql_errors_keep_existing_results_without_logging_details(caplog):
  payload = {"errors": [{"message": json.dumps(SENSITIVE), "extensions": {"errorCode": "KT-CT-4340"}}]}
  original = deepcopy(payload)
  with caplog.at_level(logging.DEBUG):
    accepted = process_graphql_response(payload, GRAPHQL_URL, "intelligent-dispatches", False, ["KT-CT-4340"])
    ignored = process_graphql_response(payload, GRAPHQL_URL, "intelligent-dispatches", True, [])

  assert accepted is None
  assert ignored is payload
  assert payload == original
  assert_private_values_absent(caplog.text)


@pytest.mark.parametrize(
  "url,label",
  [
    (GRAPHQL_URL, "kraken/graphql"),
    ("https://api.backend.octopus.energy/v1/graphql/", "octopus/graphql"),
    (PRIVATE_URL, "kraken/rest"),
    ("https://api.backend.octopus.energy/v1/products/private-product", "octopus/rest"),
    ("https://api.oegb-kraken.energy.example.invalid/v1/graphql/", "unknown"),
    ("https://private-person@example.invalid/private", "unknown"),
  ],
)
def test_response_context_only_emits_known_endpoint_and_operation_labels(url, label):
  result = response_context(url, "get-account")
  assert label in result
  assert "get-account" in result
  assert_private_values_absent(result)


@pytest.mark.parametrize(
  "context", [SENSITIVE["apiKey"], SENSITIVE["email"], "get-account\n" + SENSITIVE["token"], "unrecognised-operation"]
)
def test_unrecognised_request_context_is_omitted(context):
  result = response_context(PRIVATE_URL, context)
  assert "unknown" in result
  assert context not in result
  assert_private_values_absent(result)


@pytest.mark.parametrize(
  "code",
  [SENSITIVE["apiKey"], "KT-CT-1234\n" + SENSITIVE["token"], "KT-CT-12345", {"nested": SENSITIVE["token"]}, None],
)
def test_unrecognised_error_codes_are_replaced_with_unknown(code):
  assert graphql_error_codes([{"message": json.dumps(SENSITIVE), "extensions": {"errorCode": code}}]) == ["UNKNOWN"]


@pytest.mark.parametrize(
  "errors", [None, {}, "private error", [], [None], [{"extensions": None}], [{"extensions": []}]]
)
def test_malformed_graphql_errors_have_safe_fallback(errors):
  assert graphql_error_codes(errors) == ["UNKNOWN"]


def test_bounded_error_diagnostics_still_classify_later_authentication_error(caplog):
  errors = [{"message": json.dumps(SENSITIVE), "extensions": {"errorCode": "KT-CT-0001"}} for _ in range(10)]
  errors.append({"message": json.dumps(SENSITIVE), "extensions": {"errorCode": "KT-CT-1139"}})
  with caplog.at_level(logging.DEBUG):
    with pytest.raises(AuthenticationException) as caught:
      process_graphql_response({"errors": errors}, GRAPHQL_URL, "get-account", False, [])

  assert caught.value.errors == ["KT-CT-0001"] * 10
  assert_private_values_absent(caplog.text + exception_output(caught.value))


@pytest.mark.parametrize(
  "method,args,data",
  [
    ("async_get_account", (SENSITIVE["accountNumber"],), {"account": {}, "properties": []}),
    ("async_get_intelligent_dispatches", (SENSITIVE["accountNumber"], SENSITIVE["deviceId"]), {"devices": []}),
    ("async_get_intelligent_settings", (SENSITIVE["accountNumber"], SENSITIVE["deviceId"]), {"devices": []}),
    (
      "async_get_intelligent_devices",
      (SENSITIVE["accountNumber"],),
      {
        "devices": [
          {
            "id": SENSITIVE["deviceId"],
            "deviceType": "ELECTRIC_VEHICLES",
            "status": {"currentState": "LIVE"},
            "make": "Example",
            "model": "Example",
            "__typename": "SmartFlexVehicle",
            "provider": "EXAMPLE",
            "capabilities": [],
          }
        ]
      },
    ),
    (
      "async_get_wheel_of_fortune_spins",
      (SENSITIVE["accountNumber"],),
      {"electricity": {"spinsAllowed": 2}, "gas": {"spinsAllowed": 1}},
    ),
    (
      "async_spin_wheel_of_fortune",
      (SENSITIVE["accountNumber"], True),
      {"spinWheelOfFortune": {"prize": {"value": 5}}},
    ),
    ("async_turn_on_intelligent_bump_charge", (SENSITIVE["deviceId"],), {}),
    ("async_turn_off_intelligent_bump_charge", (SENSITIVE["deviceId"],), {}),
    ("async_turn_on_intelligent_smart_charge", (SENSITIVE["deviceId"],), {}),
    ("async_turn_off_intelligent_smart_charge", (SENSITIVE["deviceId"],), {}),
    ("async_set_intelligent_charging_duration_capped", (SENSITIVE["deviceId"], True), {}),
    ("async_update_intelligent_car_target_percentage", (SENSITIVE["accountNumber"], SENSITIVE["deviceId"], 80), {}),
    ("async_update_intelligent_car_target_time", (SENSITIVE["accountNumber"], SENSITIVE["deviceId"], time(7, 30)), {}),
  ],
)
@pytest.mark.asyncio
async def test_api_methods_do_not_add_raw_response_or_mutation_payload_logs(method, args, data, caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  client._graphql_token = SENSITIVE["token"]
  payload = {"data": {**data, "private": deepcopy(SENSITIVE)}}
  original = deepcopy(payload)
  response = make_response(200, json.dumps(payload))
  session = Mock()
  session.post.return_value.__aenter__ = AsyncMock(return_value=response)
  session.post.return_value.__aexit__ = AsyncMock(return_value=False)
  settings = IntelligentDeviceSettings.model_validate(
    {
      "id": SENSITIVE["deviceId"],
      "status": {"isSuspended": False},
      "preferences": {"targetType": "ABSOLUTE", "unit": "PERCENTAGE", "mode": "CHARGE", "schedules": []},
    }
  )

  with caplog.at_level(logging.DEBUG):
    with patch.object(client, "async_refresh_token", AsyncMock()):
      with patch.object(client, "_create_client_session", AsyncMock(return_value=session)):
        if method.startswith("async_update_intelligent_car_target_"):
          with patch.object(client, "async_get_intelligent_settings", AsyncMock(return_value=settings)):
            result = await getattr(client, method)(*args)
        else:
          result = await getattr(client, method)(*args)

  assert payload == original
  assert session.post.call_count == 1
  assert_private_values_absent(caplog.text)
  if method == "async_get_account":
    assert result["id"] == SENSITIVE["accountNumber"]
  elif method == "async_get_intelligent_devices":
    assert result[0].id == SENSITIVE["deviceId"]
  elif method == "async_get_wheel_of_fortune_spins":
    assert (result.electricity, result.gas) == (2, 1)
  elif method == "async_spin_wheel_of_fortune":
    assert result == 5


def test_invalid_jwt_does_not_emit_decoding_exception_or_token(caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  # A malformed JSON claim can include private values in the decoder's context.
  claims = base64.urlsafe_b64encode(("{" + json.dumps(SENSITIVE)).encode()).decode()
  token = "header." + claims + ".signature"
  with caplog.at_level(logging.DEBUG):
    with pytest.raises(ValueError) as caught:
      getattr(client, "_OctopusEnergyApiClient__decode_jwt_expiry")(token)

  assert "JSONDecodeError" not in exception_output(caught.value)
  assert caught.value.__suppress_context__ is True
  assert_private_values_absent(caplog.text + exception_output(caught.value))


@pytest.mark.parametrize("value", [SENSITIVE["token"], SENSITIVE["token"] + ":00:00", "25:00:00"])
def test_invalid_ready_time_does_not_expose_response_value(value):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  with pytest.raises(RequestException) as caught:
    client.__ready_time_to_time__(value)

  assert caught.value.errors == ["INVALID_TIME"]
  assert caught.value.__suppress_context__ is True
  assert_private_values_absent(exception_output(caught.value))


@pytest.mark.parametrize("value,expected", [("07:30:00", time(7, 30)), (None, None)])
def test_valid_ready_time_keeps_existing_result(value, expected):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  assert client.__ready_time_to_time__(value) == expected


@pytest.mark.parametrize(
  "method,meter_key",
  [
    ("async_get_electricity_consumption", "mpan"),
    ("async_get_gas_consumption", "mprn"),
  ],
)
@pytest.mark.asyncio
async def test_filtered_consumption_does_not_log_meter_identifiers(method, meter_key, caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  payload = {
    "results": [
      {
        "consumption": 1.2,
        "interval_start": "2026-10-31T22:00:00Z",
        "interval_end": "2026-10-31T22:30:00Z",
        "private": deepcopy(SENSITIVE),
      }
    ]
  }
  response = make_response(200, json.dumps(payload), "electricity-consumption")
  session = Mock()
  session.get.return_value.__aenter__ = AsyncMock(return_value=response)
  session.get.return_value.__aexit__ = AsyncMock(return_value=False)
  period_from = datetime(2026, 11, 1, tzinfo=timezone.utc)

  with caplog.at_level(logging.DEBUG):
    with patch.object(client, "_create_client_session", AsyncMock(return_value=session)):
      result = await getattr(client, method)(SENSITIVE[meter_key], SENSITIVE["serialNumber"], period_from=period_from)

  assert result == []
  assert_private_values_absent(caplog.text)


@pytest.mark.asyncio
async def test_header_check_logs_presence_flags_without_returned_headers(caplog):
  client = OctopusEnergyApiClient(SENSITIVE["apiKey"])
  payload = {
    "headers": {
      integration_context_header: "test-headers",
      "Authorization": "TEST",
      "User-Agent": client._default_headers["user-agent"],
      **SENSITIVE,
    }
  }
  response = make_response(200, json.dumps(payload), "test-headers")
  session = Mock()
  session.get.return_value.__aenter__ = AsyncMock(return_value=response)
  session.get.return_value.__aexit__ = AsyncMock(return_value=False)

  with caplog.at_level(logging.DEBUG):
    with patch.object(client, "_create_client_session", AsyncMock(return_value=session)):
      result = await client.async_check_headers()

  assert result is True
  assert "integration_context_header_present: True" in caplog.text
  assert_private_values_absent(caplog.text)
