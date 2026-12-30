import pytest
from datetime import datetime
from unittest.mock import AsyncMock, Mock, patch

from custom_components.octopus_energy.statistics import async_get_last_sum


@pytest.mark.asyncio
async def test_when_first_reading_of_hour_is_missing_then_that_hour_is_excluded():
  # Arrange
  latest_date = datetime.strptime("2022-02-28T00:30:00Z", "%Y-%m-%dT%H:%M:%S%z")
  add_executor_job = AsyncMock(return_value={})

  with patch("custom_components.octopus_energy.statistics.get_instance") as get_instance:
    get_instance.return_value.async_add_executor_job = add_executor_job

    # Act
    result = await async_get_last_sum(Mock(), latest_date, "octopus_energy:test")

  # Assert
  assert result == 0
  assert add_executor_job.call_args.args[3] == latest_date.replace(minute=0)
