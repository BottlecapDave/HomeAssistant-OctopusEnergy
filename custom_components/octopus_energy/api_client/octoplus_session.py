from datetime import datetime

from pydantic import BaseModel, ConfigDict, model_validator


class BaseOctoplusSession(BaseModel):
  model_config = ConfigDict(coerce_numbers_to_str=True)

  code: str | None
  start: datetime
  end: datetime
  # Derived from start/end, but kept as a field as it's adjusted when sessions are combined
  duration_in_minutes: float | None = None
  # Octopus event type (e.g. TURN_UP, WEEKEND_HAPPY_HOUR), when known
  event_type: str | None = None

  def __init__(
    self,
    code: str | None,
    start: datetime,
    end: datetime,
    **kwargs
  ):
    super().__init__(code=code, start=start, end=end, **kwargs)

  @model_validator(mode="after")
  def _set_duration_in_minutes(self):
    if self.duration_in_minutes is None:
      self.duration_in_minutes = (self.end - self.start).total_seconds() / 60
    return self
