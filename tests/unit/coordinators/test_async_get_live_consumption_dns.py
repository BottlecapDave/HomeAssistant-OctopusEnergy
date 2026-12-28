from datetime import datetime, timedelta, timezone

import pytest
from aiohttp import ClientConnectorDNSError
from aiohttp.client_reqrep import ConnectionKey

from custom_components.octopus_energy.api_client import OctopusEnergyApiClient
from custom_components.octopus_energy.coordinators.current_consumption import (
    CurrentConsumptionCoordinatorResult,
    async_get_live_consumption,
)


def dns_error():
    return ClientConnectorDNSError(ConnectionKey("example.invalid", 443, True, True, None, None, None), OSError(-3, "temporary lookup failure"))


@pytest.mark.asyncio
async def test_dns_failure_uses_same_day_cached_consumption_without_refreshing_timestamp():
    current = datetime(2025, 5, 10, 12, tzinfo=timezone.utc)
    previous = CurrentConsumptionCoordinatorResult(
        current - timedelta(hours=1), 1, 30, [{"start": current - timedelta(hours=2), "consumption": 0.4}]
    )
    client = OctopusEnergyApiClient("NOT_REAL")
    client.async_get_smart_meter_consumption = mock_dns

    result = await async_get_live_consumption(current, client, "meter", previous, 30)

    assert result.data == previous.data
    assert result.last_evaluated == previous.last_evaluated
    assert result.request_attempts == 2
    assert isinstance(result.last_error, ClientConnectorDNSError)


async def mock_dns(*args, **kwargs):
    raise dns_error()


@pytest.mark.asyncio
@pytest.mark.parametrize("previous", [None, CurrentConsumptionCoordinatorResult(
    datetime(2025, 5, 9, 23, tzinfo=timezone.utc), 1, 30, [{"consumption": 0.4}]
), CurrentConsumptionCoordinatorResult(
    datetime(2025, 5, 10, 11, tzinfo=timezone.utc), 1, 30, []
)])
async def test_dns_failure_without_valid_same_day_cache_propagates(previous):
    current = datetime(2025, 5, 10, 12, tzinfo=timezone.utc)
    client = OctopusEnergyApiClient("NOT_REAL")
    client.async_get_smart_meter_consumption = mock_dns

    with pytest.raises(ClientConnectorDNSError):
        await async_get_live_consumption(current, client, "meter", previous, 30)


@pytest.mark.asyncio
async def test_non_dns_non_api_exception_still_propagates():
    current = datetime(2025, 5, 10, 12, tzinfo=timezone.utc)
    previous = CurrentConsumptionCoordinatorResult(current - timedelta(hours=1), 1, 30, [{"value": 1}])
    client = OctopusEnergyApiClient("NOT_REAL")

    async def fail(*args, **kwargs):
        raise OSError("other connection problem")

    client.async_get_smart_meter_consumption = fail
    with pytest.raises(OSError, match="other connection problem"):
        await async_get_live_consumption(current, client, "meter", previous, 30)

@pytest.mark.asyncio
async def test_repeated_dns_then_recovery_returns_fresh_data():
    current = datetime(2025, 5, 10, 12, tzinfo=timezone.utc)
    previous = CurrentConsumptionCoordinatorResult(current - timedelta(hours=1), 1, 30, [{"value": 0.2}])
    client = OctopusEnergyApiClient("NOT_REAL")
    calls = 0

    async def fail_once(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise dns_error()

    client.async_get_smart_meter_consumption = fail_once
    failed = await async_get_live_consumption(current, client, "meter", previous, 30)
    again = await async_get_live_consumption(current + timedelta(minutes=1), client, "meter", failed, 30)
    assert failed.last_evaluated == previous.last_evaluated
    assert again.last_evaluated == previous.last_evaluated
    assert calls == 2

    async def recover(*args, **kwargs):
        return [{"start": current, "consumption": 0.9}]

    client.async_get_smart_meter_consumption = recover
    result = await async_get_live_consumption(current + timedelta(minutes=2), client, "meter", again, 30)
    assert result.data == [{"start": current, "consumption": 0.9}]
    assert result.last_evaluated == current + timedelta(minutes=2)


@pytest.mark.asyncio
async def test_cancellation_propagates():
    import asyncio
    current = datetime(2025, 5, 10, 12, tzinfo=timezone.utc)
    previous = CurrentConsumptionCoordinatorResult(current - timedelta(hours=1), 1, 30, [{"value": 1}])
    client = OctopusEnergyApiClient("NOT_REAL")

    async def cancel(*args, **kwargs):
        raise asyncio.CancelledError()

    client.async_get_smart_meter_consumption = cancel
    with pytest.raises(asyncio.CancelledError):
        await async_get_live_consumption(current, client, "meter", previous, 30)