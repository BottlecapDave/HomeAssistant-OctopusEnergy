from datetime import datetime, timedelta

from custom_components.octopus_energy.const import (
  CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY,
  CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES,
  INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS,
)
from custom_components.octopus_energy.intelligent import get_applicable_dispatch_periods
from custom_components.octopus_energy.api_client.intelligent_dispatches import (
  IntelligentDispatchItem,
  SimpleIntelligentDispatchItem,
)

now = datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_no_planned_dispatches_then_it_returns_empty_list():
  # Arrange
  planned_dispatches = None
  started_dispatches = []
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)  # ty: ignore[invalid-argument-type]

  # Assert
  assert result == []


def test_when_get_applicable_dispatch_periods_called_with_no_started_dispatches_and_mode_is_started_only_then_it_returns_empty_list():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=now,
      end=now + timedelta(hours=1),
      charge_in_kwh=1.0,
      source=INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS[0],
      location="location",
    )
  ]
  started_dispatches = None
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)  # ty: ignore[invalid-argument-type]

  # Assert
  assert result == []


def test_when_get_applicable_dispatch_periods_called_with_started_dispatches_then_it_returns_them():
  # Arrange
  planned_dispatches = None
  started_dispatches = [SimpleIntelligentDispatchItem(start=now, end=now + timedelta(hours=1))]
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)  # ty: ignore[invalid-argument-type]

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_planned_and_started_mode_and_non_smart_charge_dispatch_then_it_excludes_planned_dispatch():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=now, end=now + timedelta(hours=1), charge_in_kwh=1.0, source="not-smart-charge", location="location"
    )
  ]
  started_dispatches = []
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)

  # Assert
  assert len(result) == 0


def test_when_get_applicable_dispatch_periods_called_with_planned_and_started_only_mode_and_smart_charge_dispatch_then_it_includes_planned_dispatch():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=now,
      end=now + timedelta(hours=1),
      charge_in_kwh=1.0,
      source=INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS[0],
      location="location",
    )
  ]
  started_dispatches = []
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_overlapping_dispatches_then_it_merges_them():
  # Arrange
  started_dispatches = [
    SimpleIntelligentDispatchItem(start=now, end=now + timedelta(hours=2)),
    SimpleIntelligentDispatchItem(start=now + timedelta(hours=1), end=now + timedelta(hours=3)),
  ]
  planned_dispatches = None
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)  # ty: ignore[invalid-argument-type]

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T13:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_adjacent_dispatches_then_it_merges_them():
  # Arrange
  started_dispatches = [
    SimpleIntelligentDispatchItem(start=now, end=now + timedelta(hours=1)),
    SimpleIntelligentDispatchItem(start=now + timedelta(hours=1), end=now + timedelta(hours=2)),
  ]
  planned_dispatches = None
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)  # ty: ignore[invalid-argument-type]

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T12:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_multiple_dispatches_then_it_sorts_them_by_start_time():
  # Arrange
  started_dispatches = [
    SimpleIntelligentDispatchItem(start=now + timedelta(hours=3), end=now + timedelta(hours=4)),
    SimpleIntelligentDispatchItem(start=now, end=now + timedelta(hours=1)),
  ]
  planned_dispatches = None
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)  # ty: ignore[invalid-argument-type]

  # Assert
  assert len(result) == 2
  assert result[0].start == datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[1].start == datetime.strptime("2025-09-14T13:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[1].end == datetime.strptime("2025-09-14T14:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_both_planned_and_started_then_it_combines_them_correctly():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=now,
      end=now + timedelta(hours=1),
      charge_in_kwh=1.0,
      source=INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS[0],
      location="location",
    )
  ]
  started_dispatches = [SimpleIntelligentDispatchItem(start=planned_dispatches[0].end, end=now + timedelta(hours=3))]
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T13:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_source_none_then_it_is_included():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=now, end=now + timedelta(hours=1), charge_in_kwh=1.0, source=None, location="location"
    )
  ]
  started_dispatches = []
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)

  # Assert
  # Source as none counts as smart charge and should not be excluded
  assert result is not None
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_get_applicable_dispatch_periods_called_with_source_none_and_below_minimum_dispatch_in_minutes_then_it_is_not_included():
  # Arrange
  minimum_dispatch_in_minutes = 3
  planned_dispatches = [
    IntelligentDispatchItem(
      start=now, end=now + timedelta(minutes=1, seconds=59), charge_in_kwh=1.0, source=None, location="location"
    ),
    IntelligentDispatchItem(
      start=now + timedelta(minutes=30),
      end=now + timedelta(minutes=33),
      charge_in_kwh=1.0,
      source=None,
      location="location",
    ),
  ]
  started_dispatches = []
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode, minimum_dispatch_in_minutes)

  # Assert
  # Source as none counts as smart charge and should not be excluded
  assert result is not None
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T11:10:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:13:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_started_dispatch_is_within_planned_dispatch_and_not_started_only_then_dont_extend_by_thirty_minutes():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      end=datetime.strptime("2025-09-14T11:01:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      charge_in_kwh=1.0,
      source=INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS[0],
      location="location",
    )
  ]
  started_dispatches = [
    SimpleIntelligentDispatchItem(
      start=datetime.strptime("2025-09-14T10:30:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      end=datetime.strptime("2025-09-14T11:00:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
    )
  ]
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_PLANNED_AND_STARTED_DISPATCHES

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:30:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:01:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_started_dispatch_is_within_planned_dispatch_then_extend_by_thirty_minutes():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=datetime.strptime("2025-09-14T10:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      end=datetime.strptime("2025-09-14T11:01:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      charge_in_kwh=1.0,
      source=INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS[0],
      location="location",
    ),
    IntelligentDispatchItem(
      start=datetime.strptime("2025-09-14T11:40:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      end=datetime.strptime("2025-09-14T12:01:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      charge_in_kwh=1.0,
      source=INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS[0],
      location="location",
    ),
  ]
  started_dispatches = [
    SimpleIntelligentDispatchItem(
      start=datetime.strptime("2025-09-14T10:30:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      end=datetime.strptime("2025-09-14T11:00:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
    )
  ]
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:30:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:30:00+01:00", "%Y-%m-%dT%H:%M:%S%z")


def test_when_planned_dispatch_ends_before_started_dispatch_ends_then_dont_extend_by_thirty_minutes():
  # Arrange
  planned_dispatches = [
    IntelligentDispatchItem(
      start=datetime.strptime("2025-09-14T10:30:01+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      end=datetime.strptime("2025-09-14T10:59:59+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      charge_in_kwh=1.0,
      source=INTELLIGENT_SOURCE_SMART_CHARGE_OPTIONS[0],
      location="location",
    )
  ]
  started_dispatches = [
    SimpleIntelligentDispatchItem(
      start=datetime.strptime("2025-09-14T10:30:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
      end=datetime.strptime("2025-09-14T11:00:00+01:00", "%Y-%m-%dT%H:%M:%S%z"),
    )
  ]
  mode = CONFIG_MAIN_INTELLIGENT_RATE_MODE_STARTED_DISPATCHES_ONLY

  # Act
  result = get_applicable_dispatch_periods(planned_dispatches, started_dispatches, mode)

  # Assert
  assert len(result) == 1
  assert result[0].start == datetime.strptime("2025-09-14T10:30:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
  assert result[0].end == datetime.strptime("2025-09-14T11:00:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
