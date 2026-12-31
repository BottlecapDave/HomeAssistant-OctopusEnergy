"""Home Pro data remains available to callers without entering diagnostics."""

from datetime import datetime, timezone
import json
import logging
import traceback
from unittest.mock import AsyncMock, Mock

import aiohttp
import pytest

from custom_components.octopus_energy.api_client import (
  AuthenticationException,
  RequestException,
  ServerException,
  TimeoutException,
)
from custom_components.octopus_energy.api_client_home_pro import OctopusEnergyHomeProApiClient

PRIVATE = "PRIVATE-HOME-PRO-ACCOUNT-DATA"
TOKEN = "PRIVATE-HOME-PRO-AUTH-TOKEN"
BASE_URL = "http://private-home-pro-address.invalid"


def configure_response(monkeypatch, client, text, status=200):
  response = Mock(status=status)
  response.text = AsyncMock(return_value=text)
  session = Mock()
  session.post.return_value.__aenter__ = AsyncMock(return_value=response)
  session.post.return_value.__aexit__ = AsyncMock(return_value=False)
  monkeypatch.setattr(client, "_create_client_session", lambda: session)
  return session


def assert_private_values_absent(text):
  for value in (PRIVATE, TOKEN, BASE_URL):
    assert value not in text


@pytest.mark.parametrize(
  "status,error_type",
  [(400, RequestException), (401, AuthenticationException), (403, AuthenticationException), (500, ServerException)],
)
@pytest.mark.asyncio
async def test_http_errors_preserve_classification_without_private_data(status, error_type, caplog):
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  response = Mock(status=status)
  response.text = AsyncMock(return_value=json.dumps({"private": PRIVATE, "token": TOKEN}))
  with caplog.at_level(logging.DEBUG), pytest.raises(error_type) as caught:
    await client.__async_read_response__(response, BASE_URL + "/private-meter-id")
  assert str(status) in str(caught.value)
  assert_private_values_absent(caplog.text + "".join(traceback.format_exception(caught.value)))


@pytest.mark.parametrize(
  "status,text,expected",
  [(200, json.dumps({"private": PRIVATE}), {"private": PRIVATE}), (200, "", None), (404, PRIVATE, None)],
)
@pytest.mark.asyncio
async def test_success_and_not_found_behavior_remains_private(status, text, expected, caplog):
  response = Mock(status=status)
  response.text = AsyncMock(return_value=text)
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  with caplog.at_level(logging.DEBUG):
    result = await client.__async_read_response__(response, BASE_URL)
  assert result == expected
  assert_private_values_absent(caplog.text)


@pytest.mark.asyncio
async def test_invalid_response_json_has_safe_typed_error_and_no_decoder_chain(caplog):
  response = Mock(status=200)
  response.text = AsyncMock(return_value='{"private": "' + PRIVATE + '" invalid}')
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  with caplog.at_level(logging.DEBUG), pytest.raises(RequestException) as caught:
    await client.__async_read_response__(response, BASE_URL)
  assert_private_values_absent(caplog.text + "".join(traceback.format_exception(caught.value)))
  assert caught.value.__suppress_context__


@pytest.mark.parametrize("operation", ["consumption", "screen"])
@pytest.mark.parametrize("error_type", [aiohttp.ClientConnectionError, TimeoutError])
@pytest.mark.asyncio
async def test_transport_errors_are_safe_and_keep_timeout_classification(operation, error_type, monkeypatch, caplog):
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  session = Mock()
  session.post.side_effect = error_type(f"Request failed: {BASE_URL}; {PRIVATE}; {TOKEN}")
  monkeypatch.setattr(client, "_create_client_session", lambda: session)
  expected_error = TimeoutException if error_type is TimeoutError else RequestException
  with caplog.at_level(logging.DEBUG), pytest.raises(expected_error) as caught:
    if operation == "consumption":
      await client.async_get_consumption(True)
    else:
      await client.async_set_screen(PRIVATE, "none", "text", 100, 1)
  assert_private_values_absent(caplog.text + "".join(traceback.format_exception(caught.value)))


@pytest.mark.asyncio
async def test_ping_returns_false_without_logging_transport_details(monkeypatch, caplog):
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  session = Mock()
  session.post.side_effect = aiohttp.ClientConnectionError(f"{BASE_URL} {PRIVATE} {TOKEN}")
  monkeypatch.setattr(client, "_create_client_session", lambda: session)
  with caplog.at_level(logging.DEBUG):
    assert await client.async_ping() is False
  assert_private_values_absent(caplog.text)


@pytest.mark.parametrize("field", ["nested-json", "divisor", "consumption", "time", "demand"])
@pytest.mark.asyncio
async def test_malformed_consumption_does_not_escape_as_input_bearing_exception(field, monkeypatch, caplog):
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  consumption = {"raw": {"divisor": "03e8"}, "consumption": "5000", "instdmand": "1500", "unit": 0}
  nested = {"consum": consumption, "time": "1700000000"}
  if field == "divisor":
    consumption["raw"]["divisor"] = PRIVATE
  elif field == "consumption":
    consumption["consumption"] = PRIVATE
  elif field == "time":
    nested["time"] = PRIVATE
  elif field == "demand":
    consumption["instdmand"] = PRIVATE
  encoded = json.dumps(nested) if field != "nested-json" else '{"private": "' + PRIVATE + '" invalid}'
  configure_response(monkeypatch, client, json.dumps({"meter_consump": encoded}))
  with caplog.at_level(logging.DEBUG), pytest.raises(RequestException) as caught:
    await client.async_get_consumption(True)
  assert_private_values_absent(caplog.text + "".join(traceback.format_exception(caught.value)))


@pytest.mark.parametrize("is_electricity", [True, False])
@pytest.mark.asyncio
async def test_valid_consumption_is_preserved(is_electricity, monkeypatch, caplog):
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  nested = {
    "consum": {"raw": {"divisor": "03e8"}, "consumption": "5000", "instdmand": "1500", "unit": 0},
    "time": "1700000000",
    "private": PRIVATE,
  }
  session = configure_response(monkeypatch, client, json.dumps({"meter_consump": json.dumps(nested)}))
  with caplog.at_level(logging.DEBUG):
    result = await client.async_get_consumption(is_electricity)
  instant = datetime.fromtimestamp(1700000000, timezone.utc)
  assert result == [{"total_consumption": 5.0, "demand": 1500.0, "start": instant, "end": instant, "is_kwh": True}]
  session.post.assert_called_once_with(
    BASE_URL + ":3000/get_meter_consumption", json={"meter_type": "elec" if is_electricity else "gas"}
  )
  assert_private_values_absent(caplog.text)


@pytest.mark.asyncio
async def test_screen_success_preserves_authentication_and_payload(monkeypatch, caplog):
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  session = configure_response(monkeypatch, client, "")
  with caplog.at_level(logging.DEBUG):
    await client.async_set_screen(PRIVATE, "scroll", "text", 100, 2)
  session.post.assert_called_once_with(
    BASE_URL + ":8000/screen",
    json={"value": PRIVATE, "animationType": "scroll", "type": "text", "brightness": 100, "animationInterval": 2},
    headers={"Authorization": TOKEN},
  )
  assert_private_values_absent(caplog.text)


@pytest.mark.asyncio
async def test_response_read_failure_does_not_expose_transport_context(caplog):
  response = Mock(status=200)
  response.text = AsyncMock(side_effect=aiohttp.ClientPayloadError(f"{PRIVATE} {BASE_URL} {TOKEN}"))
  client = OctopusEnergyHomeProApiClient(BASE_URL, TOKEN)
  with caplog.at_level(logging.DEBUG), pytest.raises(RequestException) as caught:
    await client.__async_read_response__(response, BASE_URL)
  assert_private_values_absent(caplog.text + "".join(traceback.format_exception(caught.value)))
