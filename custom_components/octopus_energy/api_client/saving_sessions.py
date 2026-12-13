from datetime import datetime

from .octoplus_session import BaseOctoplusSession

class JoinSavingSessionResponse:
  is_successful: bool
  errors: list[str]

  def __init__(
    self,
    is_successful: bool,
    errors: list[str]
  ):
    self.is_successful = is_successful
    self.errors = errors

class SavingSession(BaseOctoplusSession):
  id: str
  octopoints: int | None
  targetRegions: list[str] | None = None
  availability: str | None = None
  token_cost: int | None = None
  event_type: str | None = None

  def __init__(
    self,
    id: str,
    code: str | None,
    start: datetime,
    end: datetime,
    octopoints: int | None,
    targetRegions: list[str] | None = None,
    availability: str | None = None,
    token_cost: int | None = None,
    event_type: str | None = None,
    **kwargs
  ):
    super().__init__(
      code,
      start,
      end,
      id=id,
      octopoints=octopoints,
      targetRegions=targetRegions,
      availability=availability,
      token_cost=token_cost,
      event_type=event_type,
      **kwargs
    )

class SavingSessionsResponse:
  available_power_down_events: list[SavingSession]
  joined_power_down_events: list[SavingSession]
  available_power_up_events: list[SavingSession]
  joined_power_up_events: list[SavingSession]
  region_id: str | None
  token_balance: int | None

  def __init__(
    self,
    available_power_down_events: list[SavingSession],
    joined_power_down_events: list[SavingSession],
    available_power_up_events: list[SavingSession],
    joined_power_up_events: list[SavingSession],
    region: str | None,
    token_balance: int | None = None
  ):
    self.available_power_down_events = available_power_down_events
    self.joined_power_down_events = joined_power_down_events
    self.available_power_up_events = available_power_up_events
    self.joined_power_up_events = joined_power_up_events
    self.region_id = region
    self.token_balance = token_balance
