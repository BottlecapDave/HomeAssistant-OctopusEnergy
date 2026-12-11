# Blueprints

[Blueprints](https://www.home-assistant.io/docs/automation/using_blueprints/) are an excellent way to get you up and running with the integration quickly. They can also be used as a guide for setting up new automations which you can tailor to your needs. 

## Rates

### Alert when rates change

<!-- blueprint: octopus_energy_rates_changed -->

## Consumption

### Alert when gas anomaly detected

<!-- blueprint: octopus_energy_gas_anomaly -->

!!! warning

    Like everything else with this integration, this is provided _as is_ and should be used as a guide and early warning sign.

### Alert when consumption data is late

<!-- blueprint: octopus_energy_late_consumption_data -->

## Octoplus

### Automatically join power down sessions

<!-- blueprint: octopus_energy_octoplus_join_power_down_session -->

### Automatically redeem Octoplus points for account credit

<!-- blueprint: octopus_energy_octoplus_redeem_points_for_account_credit -->

!!! info

    This will only trigger when the redeemable points go from under the threshold to over. If it's already over the threshold, then the automation will not trigger. This is by [design of Home Assistant](https://www.home-assistant.io/docs/automation/trigger/#numeric-state-trigger).

    You can manually run the automation if the redeemable points is over the threshold to get it in a state where automatic redemption will happen in the future.

### Automatically join weekend happy hour events

<!-- blueprint: octopus_energy_octoplus_join_weekend_happy_hour_event -->

Your token balance is provided by the [weekend happy hour tokens](./entities/octoplus.md#octoplus-weekend-happy-hour-tokens) sensor, and the cost of each event by the [power up events](./entities/octoplus.md#power-up-session-events) entity.

!!! info

    The deprecated [weekend happy hours](./entities/octoplus.md#octoplus-weekend-happy-hours-deprecated) sensor is still supported by this blueprint, using its `token_balance` attribute, but you should switch to the [weekend happy hour tokens](./entities/octoplus.md#octoplus-weekend-happy-hour-tokens) sensor before it is removed.

### Automatically join weekend happy hour events by rate

<!-- blueprint: octopus_energy_octoplus_join_weekend_happy_hour_event_by_rate -->

!!! info

    This blueprint requires the electricity current day and next day rates event entities. Next day rates are only populated once they have been published (usually mid afternoon); before then, only current day rates will be used.

### Alert when current consumption is approaching power down baseline

<!-- blueprint: octopus_energy_power_down_baseline_alert -->

!!! warning

    This blueprint requires sensors provided by Octopus Energy Home Mini

### Alert when current consumption has reached power up sessions baseline

<!-- blueprint: octopus_energy_power_up_baseline_reached -->

!!! warning

    This blueprint requires sensors provided by Octopus Energy Home Mini

## Intelligent

### Manual Intelligent Dispatch Refreshes

<!-- blueprint: octopus_energy_manual_intelligent_refresh -->

This uses the [intelligent dispatches service](./services.md#octopus_energyrefresh_intelligent_dispatches), firing either when a sensor from another integration determines the car has been plugged in (e.g. the plug status from the [MyEnergi integration](https://github.com/CJNE/ha-myenergi)) or when the data is stale and overdue a refresh (in case the dispatch information has changed).

!!! warning

    This blueprint requires you to be on an intelligent tariff and a way to determine that your car is plugged in from another integration.

## Wheel of Fortune

### Automatically spin wheel of fortune (single)

<!-- blueprint: octopus_energy_spin_wheel_of_fortune_single -->

### Automatically spin wheel of fortune (Dual)

<!-- blueprint: octopus_energy_spin_wheel_of_fortune_dual -->

!!! info

    Due to the nature of this blueprint, you can't manually run this automation as it relies on triggers being present

## Cost Tracker

### Automatically update tracking (negative)

<!-- blueprint: octopus_energy_cost_tracker_negative -->

### Automatically update tracking (positive)

<!-- blueprint: octopus_energy_cost_tracker_positive -->
