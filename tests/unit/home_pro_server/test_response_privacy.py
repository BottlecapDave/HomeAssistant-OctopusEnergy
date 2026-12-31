"""Exercise helper requests with in-memory accepted connections, without sockets."""

import io
import json
import traceback
from socket import socket
from typing import cast
from unittest.mock import Mock

import pytest
import requests

from home_pro_server import oeha_server as helper

PRIVATE = "PRIVATE-HOME-PRO-UPSTREAM-DATA"
TOKEN = "PRIVATE-HOME-PRO-TOKEN"
BASE_URL = "http://private-home-pro-host.invalid"
SCREEN_ID = "PRIVATE-SCREEN-IDENTIFIER"


class MemoryConnection:
  def __init__(self, request):
    self.input = io.BytesIO(request)
    self.reply = bytearray()

  def makefile(self, *args, **kwargs):
    return self.input

  def sendall(self, value):
    self.reply.extend(value)


def run_request(monkeypatch, method="POST", path="/screen", body=b"", authorized=True):
  monkeypatch.setattr(helper, "auth_token", TOKEN)
  monkeypatch.setattr(helper, "han_host", BASE_URL)
  monkeypatch.setattr(helper, "screen_host", BASE_URL)
  monkeypatch.setattr(helper, "app_name", "PRIVATE-APPLICATION-NAME")
  monkeypatch.setenv("AUTH_TOKEN", TOKEN)
  headers = f"Authorization: {TOKEN}\r\n" if authorized else ""
  request = f"{method} {path} HTTP/1.0\r\n{headers}Content-Length: {len(body)}\r\n\r\n".encode() + body
  connection = MemoryConnection(request)
  helper.RequestHandler(cast(socket, connection), ("192.0.2.99", 0), Mock())
  return bytes(connection.reply)


def assert_private_values_absent(text):
  for value in (PRIVATE, TOKEN, BASE_URL, SCREEN_ID, "PRIVATE-APPLICATION-NAME", "192.0.2.99"):
    assert value not in text


def test_upstream_get_keeps_response_without_printing_url_or_body(monkeypatch, capsys):
  response = Mock(status_code=200, text=PRIVATE)
  get = Mock(return_value=response)
  monkeypatch.setattr(helper.requests, "get", get)
  assert helper.request_get_response(BASE_URL + "/private-meter", {"meter_type": "elec"}) is response
  get.assert_called_once_with(BASE_URL + "/private-meter", json={"meter_type": "elec"})
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err)


def test_upstream_transport_exception_has_no_original_chain(monkeypatch, capsys):
  monkeypatch.setattr(
    helper.requests, "get", Mock(side_effect=requests.ConnectionError(f"{BASE_URL} {PRIVATE} {TOKEN}"))
  )
  with pytest.raises(requests.RequestException) as caught:
    helper.request_get_response(BASE_URL, {})
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err + "".join(traceback.format_exception(caught.value)))


@pytest.mark.parametrize(
  "route,result_name",
  [("get_meter_consumption", "meter_consump"), ("get_meter_status", "meter_status"), ("get_meter_info", "meter_info")],
)
def test_authorized_meter_routes_preserve_payload_without_access_log_identifiers(
  route, result_name, monkeypatch, capsys
):
  response = Mock(status_code=200, ok=True, text=PRIVATE)
  response.json.return_value = {"Status": "Success", result_name: json.dumps({"private": PRIVATE})}
  monkeypatch.setattr(helper.requests, "get", Mock(return_value=response))
  reply = run_request(monkeypatch, "GET", f"/{route}?private={PRIVATE}")
  assert b"200 OK" in reply
  assert json.loads(reply.split(b"\r\n\r\n", 1)[1]) == {"Status": "Success", result_name: {"private": PRIVATE}}
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err)


@pytest.mark.parametrize("stage", ["get", "patch"])
def test_screen_upstream_error_omits_native_response(stage, monkeypatch, capsys):
  failed = Mock(status_code=503, ok=False, text=f"{PRIVATE} {TOKEN}")
  found = Mock(status_code=200, ok=True)
  found.json.return_value = [{"_id": SCREEN_ID}]
  monkeypatch.setattr(helper.requests, "get", Mock(return_value=failed if stage == "get" else found))
  monkeypatch.setattr(helper.requests, "patch", Mock(return_value=failed))
  reply = run_request(monkeypatch, body=PRIVATE.encode())
  assert b"400 Bad Request" in reply
  body = json.loads(reply.split(b"\r\n\r\n", 1)[1])
  assert "native_response" not in body
  assert body["upstream_status"] == 503
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err + reply.decode())


def test_screen_success_preserves_authentication_and_submitted_body(monkeypatch, capsys):
  found = Mock(status_code=200, ok=True)
  found.json.return_value = [{"_id": SCREEN_ID}]
  get = Mock(return_value=found)
  update = Mock(return_value=Mock(status_code=200, ok=True, text=PRIVATE))
  monkeypatch.setattr(helper.requests, "get", get)
  monkeypatch.setattr(helper.requests, "patch", update)
  reply = run_request(monkeypatch, body=PRIVATE.encode())
  assert b"200 OK" in reply
  headers = {"Authorization": f"Basic {TOKEN}", "Content-Type": "application/json"}
  get.assert_called_once_with(BASE_URL + "/api/v1/screen/application/PRIVATE-APPLICATION-NAME", headers=headers)
  update.assert_called_once_with(BASE_URL + "/api/v1/screen/" + SCREEN_ID, headers=headers, data=PRIVATE)
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err)


@pytest.mark.parametrize("authorized,expected", [(False, b"401 Unauthorized"), (True, b"404 Not Found")])
def test_authentication_and_unknown_routes_do_not_log_raw_request(authorized, expected, monkeypatch, capsys):
  reply = run_request(monkeypatch, path="/" + PRIVATE, authorized=authorized)
  assert expected in reply
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err)


@pytest.mark.parametrize("stage", ["get", "patch", "decode"])
def test_screen_failures_have_safe_http_errors(stage, monkeypatch, capsys):
  found = Mock(status_code=200, ok=True)
  if stage == "decode":
    found.json.side_effect = ValueError(PRIVATE)
  else:
    found.json.return_value = [{"_id": SCREEN_ID}]
  monkeypatch.setattr(
    helper.requests,
    "get",
    Mock(side_effect=requests.ConnectionError(PRIVATE) if stage == "get" else None, return_value=found),
  )
  monkeypatch.setattr(helper.requests, "patch", Mock(side_effect=requests.ConnectionError(PRIVATE)))
  reply = run_request(monkeypatch, body=PRIVATE.encode())
  assert b"502 Bad Gateway" in reply
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err + reply.decode())


def test_http_parser_error_does_not_echo_request_method(monkeypatch, capsys):
  connection = MemoryConnection(f"{PRIVATE} /{TOKEN} HTTP/1.0\r\n\r\n".encode())
  helper.RequestHandler(cast(socket, connection), ("192.0.2.99", 0), Mock())
  assert b"HTTP/1.0 501 " in connection.reply
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err + bytes(connection.reply).decode())


def test_meter_decoder_failure_returns_safe_http_error(monkeypatch, capsys):
  response = Mock(status_code=200, ok=True, text=PRIVATE)
  response.json.side_effect = ValueError(PRIVATE)
  monkeypatch.setattr(helper.requests, "get", Mock(return_value=response))
  reply = run_request(monkeypatch, "GET", f"/get_meter_consumption?private={PRIVATE}")
  assert b"502 Bad Gateway" in reply
  captured = capsys.readouterr()
  assert_private_values_absent(captured.out + captured.err + reply.decode())
