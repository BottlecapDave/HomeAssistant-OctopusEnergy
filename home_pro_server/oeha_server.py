import json
import os
import sys
from urllib.parse import urlparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests

han_host = os.getenv("HAN_API_HOST")
auth_token = os.getenv("SERVER_AUTH_TOKEN")
screen_host = os.getenv('SCREEN_API_HOST')
app_name = os.getenv('APPLICATION_NAME')

class RequestHandler(BaseHTTPRequestHandler):
  def log_message(self, format, *args):
    # BaseHTTPRequestHandler's defaults include the client address and request
    # line, including query strings. Neither belongs in support logs.
    print("Home Pro helper request processed", file=sys.stderr)

  def log_request(self, code='-', size='-'):
    status = code if isinstance(code, int) else "unknown"
    print(f"Home Pro helper response: status={status}", file=sys.stderr)

  def send_error(self, code, message=None, explain=None):
    # Parser errors may otherwise echo a malformed request into the response.
    super().send_error(code)

  def do_GET(self):
    try:
      self._handle_get()
    except (requests.RequestException, ValueError, TypeError, LookupError):
      self.send_error(502)

  def _handle_get(self):
    auth_header = self.headers.get('Authorization')
    if auth_header is None or auth_header != auth_token:
      self.send_response(401)
      self.send_header('Content-type', 'text/html')
      self.end_headers()
      return

    try:
      query = urlparse(self.path).query
      params = dict(qc.split("=") for qc in query.split("&"))
    except ValueError:
      self.send_error(400)
      return

    result_name = None
    for route, name in (
      ("get_meter_consumption", "meter_consump"),
      ("get_meter_status", "meter_status"),
      ("get_meter_info", "meter_info"),
    ):
      if self.path.startswith(f"/{route}"):
        response = request_get_response(f"{han_host}/{route}", params)
        result_name = name
        break

    if result_name is None:
      self.send_response(404)
      self.send_header("Content-type", "text/plain")
      self.end_headers()
      return

    # Decode before committing headers, so a decoder/transport failure can be
    # reported without the underlying exception or a partial success response.
    output = to_response(response, result_name) if response.ok else None
    self.send_response(200)
    self.send_header("Content-type", "application/json")
    self.end_headers()
    if output is not None:
      self.wfile.write(output)

  def do_POST(self):
    try:
      self._handle_post()
    except (requests.RequestException, ValueError, TypeError, LookupError):
      self.send_error(502)

  def _handle_post(self):
    auth_header = self.headers.get('Authorization')
    if auth_header is None or auth_header != auth_token:
      self.send_response(401)
      self.send_header('Content-type', 'text/html')
      self.end_headers()
      return

    if self.path.startswith("/screen"):
      screen_auth_token = os.getenv('AUTH_TOKEN')
      if screen_auth_token is None or screen_auth_token == "":
        self.send_response(401)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        output = json.dumps({"error": "AUTH_TOKEN not set"})
        self.wfile.write(output.encode("utf8"))
        return

      if app_name is None or app_name == "":
        self.send_response(401)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        output = json.dumps({"error": "APPLICATION_NAME not set"})
        self.wfile.write(output.encode("utf8"))
        return

      headers = {
        "Authorization": f"Basic {screen_auth_token}",
        "Content-Type": "application/json"
      }

      response = requests.get(f"{screen_host}/api/v1/screen/application/{app_name}", headers=headers)
      if not response.ok:
        print(f"Home Pro screen lookup failed (status={response.status_code})")
        self.send_response(400)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        output = json.dumps({"error": "Failed to get screen info", "upstream_status": response.status_code})
        self.wfile.write(output.encode("utf8"))
        return

      first_screen = response.json()[0]
      screen_id = first_screen['_id']
      screen_url = f"{screen_host}/api/v1/screen/{screen_id}"
      print("Calling Home Pro screen API (PATCH)")
      try:
        data = self.rfile.read(int(self.headers['content-length'])).decode('utf-8')
      except (ValueError, TypeError):
        self.send_error(400)
        return
      response = requests.patch(screen_url, headers=headers, data=data)
      print(f"Home Pro screen response received (status={response.status_code})")
      if not response.ok:
        self.send_response(400)
        self.send_header("Content-type", "application/json")
        self.end_headers()
        output = json.dumps({"error": "Failed to set screen screen info", "upstream_status": response.status_code})
        self.wfile.write(output.encode("utf8"))
        return

      self.send_response(200)
      self.send_header("Content-type", "application/json")
      self.end_headers()
    else:
      self.send_response(404)
      self.send_header("Content-type", "text/plain")
      self.end_headers()


def request_get_response(url, params):
  print("Calling Home Pro meter API (GET)")
  try:
    response = requests.get(url, json=params)
  except requests.RequestException:
    raise requests.RequestException("Home Pro upstream request failed") from None
  print(f"Home Pro meter response received (status={response.status_code})")
  return response


def to_response(response: requests.Response, result_name: str):
  try:
    result = response.json()
    output = json.dumps({
      "Status": result["Status"],
      result_name: json.loads(result[result_name]),
    })
  except (ValueError, TypeError, LookupError):
    raise ValueError("Invalid Home Pro upstream response") from None
  return output.encode("utf8")


if __name__ == "__main__":
  target_port = 8000
  server_address = ("", target_port)
  httpd = HTTPServer(server_address, RequestHandler)
  print(f"Secure server started on port {target_port}...")
  httpd.serve_forever()
