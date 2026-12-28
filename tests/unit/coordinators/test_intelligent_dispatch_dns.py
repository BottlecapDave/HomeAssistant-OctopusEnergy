from datetime import datetime, timedelta

import pytest
from aiohttp import ClientConnectorDNSError
from aiohttp.client_reqrep import ConnectionKey

from custom_components.octopus_energy.api_client import OctopusEnergyApiClient
from custom_components.octopus_energy.api_client.intelligent_dispatches import (
    IntelligentDispatchItem,
    IntelligentDispatches,
    SimpleIntelligentDispatchItem,
)
from custom_components.octopus_energy.coordinators.intelligent_dispatches import (
    IntelligentDispatchesCoordinatorResult,
    async_refresh_intelligent_dispatches,
)
from custom_components.octopus_energy.intelligent import mock_intelligent_devices
from custom_components.octopus_energy.storage.intelligent_dispatches_history import IntelligentDispatchesHistory
current = datetime.strptime("2023-07-14T10:30:01+01:00", "%Y-%m-%dT%H:%M:%S%z")
last_retrieved = datetime.strptime("2023-07-14T00:00:00+01:00", "%Y-%m-%dT%H:%M:%S%z")
intelligent_device = mock_intelligent_devices()[0]


def get_account_info():
    return {
        "id": "A-XXXXXX",
        "electricity_meter_points": [{
            "mpan": "1234567890",
            "meters": [{"serial_number": "abcdefgh", "is_export": False, "is_smart_meter": True}],
            "agreements": [{"start": "2023-07-01T00:00:00+01:00", "end": "2023-08-01T00:00:00+01:00", "tariff_code": "E-1R-INTELLI-VAR-22-10-14-C", "product_code": "INTELLI-VAR-22-10-14"}],
        }],
    }


@pytest.mark.asyncio
async def test_dns_error_preserves_safe_dispatches_without_persisting():
    async def fail(*args, **kwargs):
        raise ClientConnectorDNSError(ConnectionKey("example.invalid", 443, True, True, None, None, None), OSError(-3, "temporary lookup failure"))

    async def save(*args, **kwargs):
        pytest.fail("cached dispatches must not be persisted")

    client = OctopusEnergyApiClient("NOT_REAL")
    client.async_get_intelligent_dispatches = fail
    cached = IntelligentDispatches("SMART_CONTROL_OFF", [], [], [], started_actual=[])
    previous = IntelligentDispatchesCoordinatorResult(
        last_retrieved, 1, cached, IntelligentDispatchesHistory([]), 1, last_retrieved
    )

    result = await async_refresh_intelligent_dispatches(
        current, client, get_account_info(), intelligent_device, previous, False, False, True, save, save
    )

    assert result.dispatches is cached
    assert result.last_evaluated == last_retrieved
    assert result.request_attempts == 2
    assert isinstance(result.last_error, ClientConnectorDNSError)


@pytest.mark.asyncio
@pytest.mark.parametrize("cached", [
    None,
    IntelligentDispatches("SMART_CONTROL_IN_PROGRESS", [], []),
    IntelligentDispatches("SMART_CONTROL_OFF", [
        IntelligentDispatchItem(current + timedelta(days=1), current + timedelta(days=1, minutes=30), 1, "SMART_CHARGE", None)
    ], []),
    IntelligentDispatches("SMART_CONTROL_OFF", [], [], [
        SimpleIntelligentDispatchItem(current - timedelta(minutes=10), current + timedelta(minutes=20))
    ]),
])
async def test_dns_error_propagates_without_unambiguously_safe_dispatches(cached):
    async def fail(*args, **kwargs):
        raise ClientConnectorDNSError(ConnectionKey("example.invalid", 443, True, True, None, None, None), OSError(-3, "temporary lookup failure"))

    async def save(*args, **kwargs):
        pass

    client = OctopusEnergyApiClient("NOT_REAL")
    client.async_get_intelligent_dispatches = fail
    previous = IntelligentDispatchesCoordinatorResult(
        last_retrieved, 1, cached, IntelligentDispatchesHistory([]), 1, last_retrieved
    )

    with pytest.raises(ClientConnectorDNSError):
        await async_refresh_intelligent_dispatches(
            current, client, get_account_info(), intelligent_device, previous, False, False, True, save, save
        )

@pytest.mark.asyncio
async def test_started_actual_and_completed_dispatches_are_unsafe():
    async def fail(*args, **kwargs):
        raise ClientConnectorDNSError(ConnectionKey("example.invalid", 443, True, True, None, None, None), OSError(-3, "temporary lookup failure"))
    async def save(*args, **kwargs): pass
    client = OctopusEnergyApiClient("NOT_REAL")
    client.async_get_intelligent_dispatches = fail
    active = SimpleIntelligentDispatchItem(current - timedelta(minutes=10), current + timedelta(minutes=20))
    for cached in [
        IntelligentDispatches("SMART_CONTROL_OFF", [], [], [], started_actual=[active]),
        IntelligentDispatches("SMART_CONTROL_OFF", [], [IntelligentDispatchItem(current, current + timedelta(minutes=30), 1, "SMART_CHARGE", None)]),
        IntelligentDispatches("SMART_CONTROL_OFF", None, [], [], started_actual=[]),
    ]:
        previous = IntelligentDispatchesCoordinatorResult(last_retrieved, 1, cached, IntelligentDispatchesHistory([]), 1, last_retrieved)
        with pytest.raises(ClientConnectorDNSError):
            await async_refresh_intelligent_dispatches(current, client, get_account_info(), intelligent_device, previous, False, False, True, save, save)

@pytest.mark.asyncio
async def test_repeated_dns_then_successful_dispatch_recovery():
    async def fail(*args, **kwargs):
        raise ClientConnectorDNSError(ConnectionKey("example.invalid", 443, True, True, None, None, None), OSError(-3, "temporary lookup failure"))
    async def save(*args, **kwargs): pass
    client = OctopusEnergyApiClient("NOT_REAL")
    client.async_get_intelligent_dispatches = fail
    cached = IntelligentDispatches("SMART_CONTROL_OFF", [], [], [], started_actual=[])
    previous = IntelligentDispatchesCoordinatorResult(last_retrieved, 1, cached, IntelligentDispatchesHistory([]), 1, last_retrieved)
    failed = await async_refresh_intelligent_dispatches(current, client, get_account_info(), intelligent_device, previous, False, False, True, save, save)
    again = await async_refresh_intelligent_dispatches(current + timedelta(minutes=1), client, get_account_info(), intelligent_device, failed, False, False, True, save, save)
    assert again.last_evaluated == previous.last_evaluated
    async def recover(*args, **kwargs):
        return IntelligentDispatches("SMART_CONTROL_OFF", [], [], [], started_actual=[])
    client.async_get_intelligent_dispatches = recover
    result = await async_refresh_intelligent_dispatches(current + timedelta(minutes=2), client, get_account_info(), intelligent_device, again, False, False, True, save, save)
    assert result.last_evaluated == current + timedelta(minutes=2)
    assert result.last_error is None


@pytest.mark.asyncio
async def test_dispatch_cancellation_propagates():
    import asyncio
    async def cancel(*args, **kwargs): raise asyncio.CancelledError()
    async def save(*args, **kwargs): pass
    client = OctopusEnergyApiClient("NOT_REAL")
    client.async_get_intelligent_dispatches = cancel
    cached = IntelligentDispatches("SMART_CONTROL_OFF", [], [], [], started_actual=[])
    previous = IntelligentDispatchesCoordinatorResult(last_retrieved, 1, cached, IntelligentDispatchesHistory([]), 1, last_retrieved)
    with pytest.raises(asyncio.CancelledError):
        await async_refresh_intelligent_dispatches(current, client, get_account_info(), intelligent_device, previous, False, False, True, save, save)
