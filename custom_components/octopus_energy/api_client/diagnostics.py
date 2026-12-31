"""Metadata safe to include in API logs and exception messages.

Response bodies, GraphQL messages and arbitrary URL components may contain
personal data or credentials. Prefer fixed labels and machine error codes to
redacting selected keys: new response fields should remain private by default.
"""

import re
from typing import Any
from urllib.parse import urlsplit


_REQUEST_CONTEXTS = frozenset(
  {
    "refresh-token",
    "test-headers",
    "get-account",
    "account-balance",
    "heatpump-ids",
    "heatpump-configuration",
    "heatpump-hush-mode",
    "set-heatpump-flow-temp",
    "set-heatpump-mode",
    "set-heatpump-boost",
    "saving-sessions",
    "free-electricity-sessions",
    "octoplus-scratchcard",
    "octoplus-points",
    "redeem-weekend-happy-hour",
    "join-saving-session",
    "redeem-octoplus-points",
    "home-mini-consumption",
    "electricity-rates",
    "electricity-consumption",
    "gas-rates",
    "gas-consumption",
    "get-product-info",
    "electricity-standing-charge",
    "gas-standing-charge",
    "intelligent-dispatches",
    "intelligent-settings",
    "set-intelligent-target-perc",
    "set-intelligent-target-time",
    "set-intelligent-bump",
    "set-intelligent-smart",
    "set-intelligent-charging-duration-capped",
    "get-intelligent-device",
    "wheel-of-fortune",
    "spin-wheel-of-fortune",
  }
)


def response_context(url: str, request_context: str) -> str:
  """Describe the endpoint and operation without logging URLs or arbitrary text."""
  endpoint = "unknown"
  try:
    parsed = urlsplit(url)
    service = {
      "api.oegb-kraken.energy": "kraken",
      "api.backend.octopus.energy": "octopus",
    }.get(parsed.hostname)
    if service is not None:
      endpoint = f"{service}/{'graphql' if 'graphql' in parsed.path else 'rest'}"
    elif parsed.hostname == "oe-api.davidskendall.co.uk":
      endpoint = "free-electricity-sessions"
  except ValueError:
    pass

  context = request_context if request_context in _REQUEST_CONTEXTS else "unknown"
  return f"endpoint={endpoint}; context={context}"


def safe_api_error_codes(errors: Any) -> list[str]:
  """Bound a code list and discard prose, unexpected values and unknown codes."""
  if not isinstance(errors, list) or not errors:
    return ["UNKNOWN"]

  fixed_codes = {"INVALID_RESPONSE", "INVALID_JSON", "INVALID_TIME", "TRANSPORT_ERROR"}
  return [
    code
    if isinstance(code, str) and (code in fixed_codes or re.fullmatch(r"(?:KT-[A-Z]{2}-[0-9]{4}|OE-[0-9]{4})", code))
    else "UNKNOWN"
    for code in errors[:10]
  ]


def graphql_error_codes(errors: Any) -> list[str]:
  """Extract bounded machine codes, never server-supplied error messages."""
  if not isinstance(errors, list) or not errors:
    return ["UNKNOWN"]

  codes = []
  for error in errors[:10]:
    extensions = error.get("extensions") if isinstance(error, dict) else None
    code = extensions.get("errorCode") if isinstance(extensions, dict) else None
    codes.append(
      code if isinstance(code, str) and re.fullmatch(r"(?:KT-[A-Z]{2}-[0-9]{4}|OE-[0-9]{4})", code) else "UNKNOWN"
    )
  return codes
