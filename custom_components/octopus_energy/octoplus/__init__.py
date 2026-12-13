from datetime import datetime, timedelta

from homeassistant.util.dt import as_local

from ..api_client.scratchcard import OctoplusScratchcardResponse
from ..api_client.octoplus_session import BaseOctoplusSession
from ..api_client.saving_sessions import SavingSession

def combine_events(sorted_events: list[BaseOctoplusSession]) -> list[BaseOctoplusSession]:
  if not sorted_events:
    return []

  combined_events = [sorted_events[0]]
  for event in sorted_events[1:]:
    last_event = combined_events[-1]
    if event.start <= last_event.end:
      last_event.end = max(last_event.end, event.end)
      last_event.duration_in_minutes = (last_event.end - last_event.start).total_seconds() / 60
    else:
      combined_events.append(event)

  return combined_events

def current_octoplus_sessions_event(current_date: datetime, events: list[BaseOctoplusSession]) -> BaseOctoplusSession | None:
  if events is None:
    return None

  sorted_events = combine_events(sorted(events, key=lambda event: event.start))

  current_event = None
  for event in sorted_events:
    if event.start <= current_date and event.end >= current_date:
      current_event = event
      break

  if current_event is None:
    return None

  return current_event

def get_next_octoplus_sessions_event(current_date: datetime, events: list[BaseOctoplusSession]) -> BaseOctoplusSession | None:
  if events is None:
    return None

  sorted_events = combine_events(sorted(events, key=lambda event: event.start))

  next_event = None
  for event in sorted_events:
    if event.start > current_date:
      next_event = event
      break

  if next_event is None:
    return None

  return next_event

class OctoplusSessionConsumptionDate:
  start: datetime
  end: datetime

  def __init__(self, start: datetime, end: datetime):
    self.start = start
    self.end = end

def is_new_octoplus_session_date_valid(saving_session_start: datetime, previous_octoplus_sessions: list[SavingSession]):
  start_of_day = saving_session_start.replace(hour=0, minute=0, second=0, microsecond=0)
  end_of_day = start_of_day + timedelta(days=1)
  for saving_session in previous_octoplus_sessions:
    if saving_session.start >= start_of_day and saving_session.start <= end_of_day:
      return False
  
  return True

def get_filtered_consumptions(consumptions: list, target_consumption_dates: list[OctoplusSessionConsumptionDate]):

  filtered_consumptions = []
  if target_consumption_dates is not None and consumptions is not None:
    for target_consumption_date in target_consumption_dates:
      for consumption in consumptions:
        if consumption["start"] >= target_consumption_date.start and consumption["start"] <= target_consumption_date.end and consumption["end"] >= target_consumption_date.start and consumption["end"] <= target_consumption_date.end:
          filtered_consumptions.append(consumption)
  
  return filtered_consumptions

def get_target_consumption_days(saving_session: datetime):
  saving_session_day = as_local(saving_session).weekday()
  if (saving_session_day >= 5):
    return 4
  
  return 10

def get_octoplus_session_weekend_dates(start: datetime, target_consumption_dates: int, hours: timedelta, previous_octoplus_sessions: list[BaseOctoplusSession]):
  dates: list[OctoplusSessionConsumptionDate] = []

  new_start = start
  while len(dates) < target_consumption_dates:
    new_start = new_start - timedelta(days=1)
    if (is_new_octoplus_session_date_valid(new_start, previous_octoplus_sessions) and new_start.weekday() >= 5):
      dates.append(OctoplusSessionConsumptionDate(new_start, new_start + hours))
  
  return dates

def get_octoplus_session_weekday_dates(start: datetime, target_consumption_dates: int, hours: timedelta, previous_octoplus_sessions: list[BaseOctoplusSession]):
  dates: list[OctoplusSessionConsumptionDate] = []

  new_start = start
  while len(dates) < target_consumption_dates:
    new_start = new_start - timedelta(days=1)
    if (is_new_octoplus_session_date_valid(new_start, previous_octoplus_sessions) and new_start.weekday() < 5):
      dates.append(OctoplusSessionConsumptionDate(new_start, new_start + hours))

  return dates

def get_octoplus_session_consumption_dates(saving_session: BaseOctoplusSession, previous_saving_sessions: list[BaseOctoplusSession]) -> list[OctoplusSessionConsumptionDate]:
  hours = saving_session.end - saving_session.start
  local_start = as_local(saving_session.start)
  target_consumption_dates = get_target_consumption_days(local_start)
  saving_session_day = local_start.weekday()
  if (saving_session_day >= 5):
    return get_octoplus_session_weekend_dates(local_start, target_consumption_dates, hours, previous_saving_sessions)
  else:
    return get_octoplus_session_weekday_dates(local_start, target_consumption_dates, hours, previous_saving_sessions)

class OctoplusSessionBaseline:
  start: datetime
  end: datetime
  baseline: float
  consumption_items: list
  is_incomplete_calculation: bool

  def __init__(self, start: datetime, end: datetime, baseline: float, consumption_items: list, is_incomplete_calculation: bool):
    self.start = start
    self.end = end
    self.baseline = baseline
    self.consumption_items = consumption_items
    self.is_incomplete_calculation = is_incomplete_calculation

class OctoplusSessionBaselinesResult:
  current_target: OctoplusSessionBaseline
  total_baseline: float
  baselines: list[OctoplusSessionBaseline]

  def __init__(self, current_target: OctoplusSessionBaseline, total_baseline: float, baselines: list[OctoplusSessionBaseline]):
    self.current_target = current_target
    self.total_baseline = total_baseline
    self.baselines = baselines

def get_octoplus_session_thirty_minute_periods(saving_session: BaseOctoplusSession):
  periods = []
  current = saving_session.start
  while (current < saving_session.end):
    periods.append({ "start": current, "end": current + timedelta(minutes=30)})
    current += timedelta(minutes=30)

  return periods

def get_octoplus_session_target(current: datetime, octoplus_session: BaseOctoplusSession | None, consumption_data: list) -> OctoplusSessionBaselinesResult:
  if octoplus_session is None:
    return None
  
  if current > octoplus_session.end:
    return None

  # Split our saving session into thirty minute periods and work out which period we're within
  octoplus_session_periods = get_octoplus_session_thirty_minute_periods(octoplus_session)
  current_octoplus_session_period_index = 0
  if current > octoplus_session.start:
    for index in range(len(octoplus_session_periods)):
      if current >= octoplus_session_periods[index]["start"] and current <= octoplus_session_periods[index]["end"]:
        current_octoplus_session_period_index = index
        break

  target_consumption_days = get_target_consumption_days(octoplus_session.start)

  # Work out which consumption data is applicable for each saving session period and what our overall target is
  targets: list[OctoplusSessionBaseline] = []
  for saving_session_period in octoplus_session_periods:
    target_consumption_data = []
    local_period_start = as_local(saving_session_period["start"])
    for item in consumption_data:
      local_item_start = as_local(item["start"])
      if local_item_start.hour == local_period_start.hour and local_item_start.minute == local_period_start.minute:
        target_consumption_data.append(item)

    targets.append(OctoplusSessionBaseline(saving_session_period["start"],
                                       saving_session_period["end"],
                                       sum(map(lambda item: item["consumption"], target_consumption_data)) / len(target_consumption_data) if len(target_consumption_data) != 0 else 0,
                                       target_consumption_data,
                                       len(target_consumption_data) != target_consumption_days))

  current_target = targets[current_octoplus_session_period_index]

  return OctoplusSessionBaselinesResult(current_target, sum(map(lambda target: target.baseline, targets)), targets)


def is_scratchcard_available(data: OctoplusScratchcardResponse | None) -> bool:
  return data is not None and data.has_active_session and not data.has_scratchcard

WEEKEND_HAPPY_HOUR_EVENT_TYPE = "WEEKEND_HAPPY_HOUR"

def adjust_weekend_happy_hour_rates(rates: list | None, joined_power_up_events: list[BaseOctoplusSession] | None) -> list | None:
  """Make rates free for periods covered by a joined weekend happy hour.

  Unlike free electricity/power up sessions, all import during a weekend happy hour is free (there's no baseline),
  so the rate can be zeroed. The 16kWh cap Octopus applies per happy hour isn't taken into account.
  """
  if rates is None or len(rates) < 1 or joined_power_up_events is None:
    return rates

  happy_hours = [event for event in joined_power_up_events if event.event_type == WEEKEND_HAPPY_HOUR_EVENT_TYPE]
  if len(happy_hours) < 1:
    return rates

  adjusted_rates = []
  for rate in rates:
    if any(event.start <= rate["start"] and rate["end"] <= event.end for event in happy_hours):
      adjusted_rate = rate.copy()
      adjusted_rate["value_inc_vat"] = 0
      adjusted_rates.append(adjusted_rate)
    else:
      adjusted_rates.append(rate)

  return adjusted_rates
