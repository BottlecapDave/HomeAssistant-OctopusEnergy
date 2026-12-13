import json
from unittest.mock import AsyncMock, Mock, patch

import pytest

from custom_components.octopus_energy.api_client import OctopusEnergyApiClient, integration_context_header

@pytest.mark.asyncio
async def test_when_sessions_are_retrieved_then_event_type_is_populated():
  def available_event(id: str, event_type: str):
    return {
      "id": id,
      "code": f"CODE_{id}",
      "rewardPerKwhInOctoPoints": None,
      "startAt": "2026-12-13T09:00:00Z",
      "endAt": "2026-12-13T10:00:00Z",
      "targetRegion": None,
      "eventType": event_type,
      "capacityStatus": "AVAILABLE",
      "tokenCost": 2,
    }

  def joined_event(id: str, event_type: str):
    return {
      "eventId": id,
      "startAt": "2026-12-13T09:00:00Z",
      "endAt": "2026-12-13T10:00:00Z",
      "rewardGivenInOctoPoints": None,
      "eventType": event_type,
    }

  response = Mock(status=200)
  response.request_info.headers = {integration_context_header: "saving-sessions"}
  response.text = AsyncMock(return_value=json.dumps({"data": {"savingSessions": {
    "events": [available_event("1", "TURN_DOWN"), available_event("2", "TURN_UP"), available_event("3", "WEEKEND_HAPPY_HOUR")],
    "account": {
      "signedUpMeterPoint": None,
      "tokenBalance": 4,
      "joinedEvents": [joined_event("4", "TURN_DOWN"), joined_event("5", "TURN_UP"), joined_event("6", "WEEKEND_HAPPY_HOUR")],
    },
  }}}))
  session = Mock()
  session.post.return_value.__aenter__ = AsyncMock(return_value=response)
  session.post.return_value.__aexit__ = AsyncMock(return_value=False)

  client = OctopusEnergyApiClient("test-api-key")
  with patch.object(client, "async_refresh_token", AsyncMock()):
    with patch.object(client, "_create_client_session", AsyncMock(return_value=session)):
      result = await client.async_get_saving_sessions("A-12345678")

  def types(events):
    return [(event.id, event.event_type) for event in events]

  assert types(result.available_power_down_events) == [("1", "TURN_DOWN")]
  assert types(result.available_power_up_events) == [("2", "TURN_UP"), ("3", "WEEKEND_HAPPY_HOUR")]
  assert types(result.joined_power_down_events) == [("4", "TURN_DOWN")]
  assert types(result.joined_power_up_events) == [("5", "TURN_UP"), ("6", "WEEKEND_HAPPY_HOUR")]
