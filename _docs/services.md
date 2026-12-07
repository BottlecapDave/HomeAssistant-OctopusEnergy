# Services

There are a few services available within this integration, which are detailed here.

## Octoplus

The following services are available if your account is enrolled into [Octoplus](./entities/octoplus.md).

<!-- service: join_octoplus_power_down_session_event -->

When used, it may take a couple of minutes for the other sensors to refresh the changes.

<!-- service-fields: join_octoplus_power_down_session_event
target: >-
  The name of the target sensor whose configuration is to be updated. This should always point at the [power down events](./entities/octoplus.md#power-down-events) entity.
-->

This service supports an optional response. If the event is joined successfully, calling the service with `response_variable` (or `return_response: true` when using `hass.services.async_call`) will return `{"success": true}`. If the event cannot be joined (e.g. it no longer exists), the service call will fail and raise an error containing the reason, allowing the failure to be trapped in automations/scripts.

#### Automation Example

For an automation example, please refer to the available [blueprint](./blueprints.md#automatically-join-power-down-sessions).

<!-- service: join_octoplus_saving_session_event -->

!!! warning

    This service is superceded by [octopus_energy.join_octoplus_power_down_session_event](#octopus_energyjoin_octoplus_power_down_session_event) above. Prefer that service for new automations. See [this ADR](./architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions.md) for more information.

When used, it may take a couple of minutes for the other sensors to refresh the changes.

<!-- service-fields: join_octoplus_saving_session_event
target: >-
  The name of the target sensor whose configuration is to be updated. This should always point at the [saving session events](./entities/octoplus.md#saving-session-events) entity.
-->

This service supports an optional response. If the event is joined successfully, calling the service with `response_variable` (or `return_response: true` when using `hass.services.async_call`) will return `{"success": true}`. If the event cannot be joined (e.g. it no longer exists), the service call will fail and raise an error containing the reason, allowing the failure to be trapped in automations/scripts.

<!-- service: join_octoplus_weekend_happy_hour_event -->

When used, it may take a couple of minutes for the other sensors to refresh the changes.

!!! info
    The [power up events](./entities/octoplus.md#power-up-session-events) entity is disabled by default, so it will need enabling before this service can be used. Targeting any other entity will raise an error naming the entity to use.

<!-- service-fields: join_octoplus_weekend_happy_hour_event
target: >-
  The name of the target sensor whose configuration is to be updated. This should always point at the [power up events](./entities/octoplus.md#power-up-session-events) entity.
-->

This service supports an optional response. If the event is joined successfully, calling the service with `response_variable` (or `return_response: true` when using `hass.services.async_call`) will return `{"success": true}`. If the event cannot be joined (e.g. it no longer exists), the service call will fail and raise an error containing the reason, allowing the failure to be trapped in automations/scripts.

#### Automation Example

For an automation example, please refer to the available [blueprint](./blueprints.md#automatically-join-weekend-happy-hour-events).

<!-- service: redeem_octoplus_points_into_account_credit -->

!!! info
    This service is only available if you have signed up to Octoplus

<!-- service-fields: redeem_octoplus_points_into_account_credit
target: >-
  The name of the Octoplus points that hold the points to be redeemed. This should always point at one of the [octoplus points sensor](./entities/octoplus.md#octoplus-points) entities.
-->

#### Automation Example

For automation examples, please refer to the available [blueprints](./blueprints.md#automatically-redeem-octoplus-points-for-account-credit).

## Wheel of fortune

<!-- service: spin_wheel_of_fortune -->

[Wheel of fortune](./entities/wheel_of_fortune.md) spins are awarded to users every month. No point letting them go to waste :)

<!-- service-fields: spin_wheel_of_fortune
target: >-
  The name of the wheel of fortune sensor that represents the type of spin to be made. This should always point at one of the [wheel of fortune sensors](./entities/wheel_of_fortune.md) entities.
-->

Once the spin has completed, the [wheel of fortune sensors](./entities/wheel_of_fortune.md) are refreshed straight away. The service will fail if the spin could not be made.

This service optionally returns the following [response data](https://www.home-assistant.io/docs/scripts/perform-actions/#use-templates-to-handle-response-data) for each targeted entity

| Attribute                | Type      | Description                                                                                                           |
| ------------------------ | --------- | --------------------------------------------------------------------------------------------------------------------- |
| `prize_value`            | `integer` | The value of the prize that was won, as reported by Octopus Energy. This will be empty if the spin didn't win a prize with a value. The unit of the prize is not currently known by the integration, so depending on your account this could be Octoplus points or account credit in pence. |

#### Automation Example

For automation examples, please refer to the available [blueprints](./blueprints.md#wheel-of-fortune).

The response data can be captured using `response_variable`. The response is keyed by the entity id of each targeted sensor.

```yaml
- action: octopus_energy.spin_wheel_of_fortune
  target:
    entity_id: sensor.octopus_energy_{{ACCOUNT_ID}}_wheel_of_fortune_spins_electricity
  response_variable: spin_result
- action: persistent_notification.create
  data:
    message: >
      Wheel of fortune prize: {{ (spin_result.values() | first).prize_value }}
```

## Cost Trackers

The following services are available if you have set up at least one [cost tracker](./setup/cost_tracker.md).

<!-- service: update_cost_tracker -->

<!-- service-fields: update_cost_tracker
target: >-
  The name of the cost tracker sensor(s) whose configuration is to be updated.
-->

#### Automation Example

For automation examples, please refer to the available [blueprints](./blueprints.md#cost-tracker).

<!-- service: reset_cost_tracker -->

This can be used to reset a cost tracker before it's normal reset time.

<!-- service-fields: reset_cost_tracker
target: >-
  The name of the cost tracker sensor(s) that should be reset.
-->

<!-- service: adjust_accumulative_cost_tracker -->

<!-- service-fields: adjust_accumulative_cost_tracker
target: >-
  The name of the cost tracker sensor(s) that should be updated (e.g. `sensor.octopus_energy_cost_tracker_{{COST_TRACKER_NAME}}_week` or `sensor.octopus_energy_cost_tracker_{{COST_TRACKER_NAME}}_month`).
-->

<!-- service: adjust_cost_tracker -->

<!-- service-fields: adjust_cost_tracker
target: >-
  The name of the cost tracker sensor(s) that should be updated (e.g. `sensor.octopus_energy_cost_tracker_{{COST_TRACKER_NAME}}`).
-->

## Heat Pump

The following services are available if you have a heat pump registered against your account.

<!-- service: boost_heat_pump_zone -->

<!-- service-fields: boost_heat_pump_zone
target: >-
  The name of the heat pump zone boost mode should be applied to (e.g. `climate.octopus_energy_heat_pump_{{HEAT_PUMP_ID}}_{{ZONE_CODE}}`).
-->

!!! note

    If you boost and a target temperature is both not provided and not defined on the sensor itself, then a default value will be set. This will be 30 degrees C.

<!-- service: boost_water_heater -->

<!-- service-fields: boost_water_heater
target: >-
  The name of the heat pump water heater boost mode should be applied to (e.g. `water_heater.octopus_energy_heat_pump_{{HEAT_PUMP_ID}}`).
-->

!!! note

    If you boost and a target temperature is both not provided and not defined on the sensor itself, then a default value will be set. This will be 50 degrees C.

<!-- service: set_heat_pump_flow_temp_config -->

!!! note
    Corresponding sensors will not update straight away upon calling.

<!-- service-fields: set_heat_pump_flow_temp_config
target: >-
  Any climate entity belonging to the heat pump which the configuration should be applied to (e.g. `climate.octopus_energy_heat_pump_{{HEAT_PUMP_ID}}_{{ZONE_CODE}}`).
-->

<!-- service: set_heat_pump_hush_mode -->

!!! note
    There does not seem to be any API that can be used to determine if a heat pump is in hush mode or not

<!-- service-fields: set_heat_pump_hush_mode
target: >-
  Any climate entity belonging to the heat pump which the configuration should be applied to (e.g. `climate.octopus_energy_heat_pump_{{HEAT_PUMP_ID}}_{{ZONE_CODE}}`).
-->

## Intelligent

The following services are available if you are on an intelligent tariff.

<!-- service: set_charging_duration_capped -->

<!-- service-fields: set_charging_duration_capped
target: >-
  The smart charge switch entity for the intelligent device you want to update (e.g. `switch.octopus_energy_{{DEVICE_ID}}_intelligent_smart_charge`).
-->

!!! info

    The cap can also be seen and changed with the [charging duration capped switch](./entities/intelligent.md#charging-duration-capped).

<!-- service: refresh_intelligent_dispatches -->

!!! info

    This service is only available if you have switched to [manual polling](./setup/account.md#manually-refresh-intelligent-dispatches) in your configuration.

!!! warning

    This service can only be called once every minute to a maximum of 20 times per hour.

<!-- service-fields: refresh_intelligent_dispatches
target: >-
  The [dispatching](./entities/intelligent.md#is-dispatching) entity that you want to refresh the content for (e.g. `binary_sensor.octopus_energy_{{DEVICE_ID}}_intelligent_dispatching`).
-->

#### Automation Example

For an automation example, please refer to the available [blueprint](./blueprints.md#manual-intelligent-dispatch-refreshes).

<!-- service: get_point_in_time_intelligent_dispatch_history -->

This can be used to determine why [is dispatching](./entities/intelligent.md#is-dispatching) or [off peak](./entities/electricity.md#off-peak) might have turned on during a certain time period.

!!! info

    The OE API doesn't provide historic intelligent dispatch information, so this information is stored locally as it changes. Therefore depending on how often your dispatch information refreshes, it can take a while for data to become available.

!!! note

    The data that powers this service is available at `config/.storage/octopus_energy.intelligent_dispatches_history_{{DEVICE_ID}}`


<!-- service-fields: get_point_in_time_intelligent_dispatch_history
target: >-
  The [dispatching](./entities/intelligent.md#is-dispatching) entity that you want to refresh the content for (e.g. `binary_sensor.octopus_energy_{{DEVICE_ID}}_intelligent_dispatching`).
-->


## Miscellaneous

<!-- service: purge_invalid_external_statistic_ids -->

This is useful if you've been using the integration and obtained new smart meters.

!!! info

    This service can only be used by Home Assistant administrators.

<!-- service: clear_all_cache_files -->

This is useful if you suspect cached data has become stale or corrupted.

!!! info

    This service can only be used by Home Assistant administrators.

<!-- service: run_graphql_query -->

This is not intended to be relied upon within automations/scripts.

!!! info

    This service can only be used by Home Assistant administrators.

<!-- service-fields: run_graphql_query -->

This service returns the raw response (including any `errors`) from the graphql endpoint, so it can be inspected when reporting/diagnosing issues.

<!-- service: refresh_previous_consumption_data -->

This is useful when you've just installed the integration and want old data brought in or a previous consumption sensor fails to import (e.g. data becomes available outside of the configured offset). The service will raise a notification when the refreshing starts and finishes.

!!! info

    This service can only be used by Home Assistant administrators.

This service is only available for the following sensors

- `sensor.octopus_energy_electricity_{{METER_SERIAL_NUMBER}}_{{MPAN_NUMBER}}_previous_accumulative_consumption` (this will populate both consumption and cost)
- `sensor.octopus_energy_gas_{{METER_SERIAL_NUMBER}}_{{MPRN_NUMBER}}_previous_accumulative_consumption_m3` (this will populate both consumption and cost for both m3 and kwh)

<!-- service-fields: refresh_previous_consumption_data
target: >-
  One of the previous accumulative consumption sensors listed above.
-->

!!! information

    Due to limitations with Home Assistant entities, this service will only refresh data for the associated statistic ids used for the recommended approach in the [energy dashboard](./setup/energy_dashboard.md#previous-day-consumption). This will not update the history of the entities themselves.

!!! warning

    If you are on intelligent, the cost data will not be correct for charges outside of the normal off peak times. This is because this data isn't available.