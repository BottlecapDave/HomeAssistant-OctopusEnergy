import logging
from datetime import datetime, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import StatisticData
from homeassistant.components.recorder.statistics import statistics_during_period

from ..const import DOMAIN
from ..utils import get_active_tariff
from ..utils.conversions import consumption_cost_in_pence

_LOGGER = logging.getLogger(__name__)


def _is_last_of_hour(consumptions, index: int):
  # Readings can be missing, so the hour can't be worked out from the position in the list
  next_index = index + 1
  return next_index == len(consumptions) or consumptions[next_index]["start"].replace(
    minute=0, second=0, microsecond=0
  ) != consumptions[index]["start"].replace(minute=0, second=0, microsecond=0)


def build_consumption_statistics(
  current: datetime, consumptions, rates, consumption_key: str, latest_total_sum: float, target_rate=None
):
  last_reset = consumptions[0]["start"].replace(minute=0, second=0, microsecond=0)
  sums = {
    "total": latest_total_sum,
  }
  states = {
    "total": 0,
  }

  total_statistics = []

  _LOGGER.debug(f"total_sum: {latest_total_sum}; target_rate: {target_rate}; last_reset: {last_reset};")

  for index in range(len(consumptions)):
    consumption = consumptions[index]
    consumption_from = consumption["start"]
    consumption_to = consumption["end"]
    start = consumption["start"].replace(minute=0, second=0, microsecond=0)

    try:
      rate = next(r for r in rates if r["start"] == consumption_from and r["end"] == consumption_to)
    except StopIteration:
      raise Exception(f"Failed to find rate for consumption between {consumption_from} and {consumption_to}")

    if target_rate is None or target_rate == rate["value_inc_vat"]:
      sums["total"] += consumption[consumption_key]
      states["total"] += consumption[consumption_key]

    _LOGGER.debug(
      f"index: {index}; start: {start}; sums: {sums}; states: {states}; added: {_is_last_of_hour(consumptions, index)}"
    )

    if _is_last_of_hour(consumptions, index):
      total_statistics.append(
        StatisticData(start=start, last_reset=last_reset, sum=sums["total"], state=states["total"])
      )

  return total_statistics


def build_cost_statistics(
  current: datetime, consumptions, rates, consumption_key: str, latest_total_sum: float, target_rate=None
):
  last_reset = consumptions[0]["start"].replace(minute=0, second=0, microsecond=0)
  sums = {"total": latest_total_sum}
  states = {"total": 0}

  total_statistics = []

  _LOGGER.debug(f"total_sum: {latest_total_sum}; target_rate: {target_rate}; last_reset: {last_reset};")

  for index in range(len(consumptions)):
    consumption = consumptions[index]
    consumption_from = consumption["start"]
    consumption_to = consumption["end"]
    start = consumption["start"].replace(minute=0, second=0, microsecond=0)

    try:
      rate = next(r for r in rates if r["start"] == consumption_from and r["end"] == consumption_to)
    except StopIteration:
      raise Exception(f"Failed to find rate for consumption between {consumption_from} and {consumption_to}")

    if target_rate is None or target_rate == rate["value_inc_vat"]:
      # Rounding each half hourly cost to the nearest penny before summing skews
      # the total, so the conversion to pounds is done without rounding
      cost_pounds = consumption_cost_in_pence(consumption[consumption_key], rate["value_inc_vat"]) / 100
      sums["total"] += cost_pounds
      states["total"] += cost_pounds

    _LOGGER.debug(
      f"index: {index}; start: {start}; sums: {sums}; states: {states}; added: {_is_last_of_hour(consumptions, index)}"
    )

    if _is_last_of_hour(consumptions, index):
      total_statistics.append(
        StatisticData(start=start, last_reset=last_reset, sum=sums["total"], state=states["total"])
      )

  return total_statistics


async def async_get_last_sum(hass: HomeAssistant, latest_date: datetime, statistic_id: str) -> float | None:
  # The first reading of an hour can be missing, so exclude that hour's own statistic from a previous import
  latest_date = latest_date.replace(minute=0, second=0, microsecond=0)
  last_total_stat = await get_instance(hass).async_add_executor_job(
    statistics_during_period, hass, latest_date - timedelta(days=7), latest_date, {statistic_id}, "hour", None, {"sum"}
  )
  total_sum = (
    last_total_stat[statistic_id][-1]["sum"]
    if statistic_id in last_total_stat and len(last_total_stat[statistic_id]) > 0
    else 0
  )

  return total_sum


def get_statistic_ids_to_remove(now, account_info):
  external_statistic_ids_to_remove = []

  if account_info is None:
    return external_statistic_ids_to_remove

  if len(account_info["electricity_meter_points"]) > 0:
    for point in account_info["electricity_meter_points"]:
      # We only care about points that have active agreements
      electricity_tariff = get_active_tariff(now, point["agreements"])
      if electricity_tariff is None:
        for meter in point["meters"]:
          external_statistic_ids_to_remove.append(
            f"{DOMAIN}:electricity_{meter['serial_number']}_{point['mpan']}{'_export' if meter['is_export'] == True else ''}_previous_accumulative_consumption"
          )
          external_statistic_ids_to_remove.append(
            f"{DOMAIN}:electricity_{meter['serial_number']}_{point['mpan']}{'_export' if meter['is_export'] == True else ''}_previous_accumulative_cost"
          )
          external_statistic_ids_to_remove.append(
            f"{DOMAIN}:electricity_{meter['serial_number']}_{point['mpan']}_previous_accumulative_cost"
          )
          _LOGGER.info(
            f"Skipping electricity meter due to no active agreement; mpan: {point['mpan']}; serial number: {meter['serial_number']}"
          )
  else:
    _LOGGER.info("No electricity meters available")

  if len(account_info["gas_meter_points"]) > 0:
    for point in account_info["gas_meter_points"]:
      # We only care about points that have active agreements
      gas_tariff = get_active_tariff(now, point["agreements"])
      if gas_tariff is None:
        for meter in point["meters"]:
          external_statistic_ids_to_remove.append(
            f"{DOMAIN}:gas_{meter['serial_number']}_{point['mprn']}_previous_accumulative_consumption"
          )
          external_statistic_ids_to_remove.append(
            f"{DOMAIN}:gas_{meter['serial_number']}_{point['mprn']}_previous_accumulative_cost"
          )
          _LOGGER.info(
            f"Skipping gas meter due to no active agreement; mprn: {point['mprn']}; serial number: {meter['serial_number']}"
          )
  else:
    _LOGGER.info("No gas meters available")

  return external_statistic_ids_to_remove
