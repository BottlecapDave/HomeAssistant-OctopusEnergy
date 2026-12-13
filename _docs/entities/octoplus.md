# Octoplus

To support Octopus Energy's [octoplus programme](https://octopus.energy/octoplus/), the following entities are available

## Octoplus Points

`sensor.octopus_energy_{{ACCOUNT_ID}}_octoplus_points`

Determines the current Octoplus points balance. This sensor will only be available if you have enrolled on the octoplus programme. 

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor.

| Attribute | Type | Description |
|-----------|------|-------------|
| `redeemable_points` | `integer` | The number of points that can be redeemed into account credit |
| `data_last_retrieved` | `datetime` | The date/time the underlying data was last retrieved from Octopus Energy APIs |

## Octoplus Scratchcard Available

`binary_sensor.octopus_energy_{{ACCOUNT_ID}}_octoplus_scratchcard_available`

Indicates whether the weekly Octoplus scratchcard is available to scratch. It is `on` when Octopus reports an active session with no scratchcard, and `off` when there is no active session or the scratchcard has already been scratched.

The [Octoplus Monday Scratchcard](https://octopus.energy/press/more-news-press-releases/scratch-sip-win-octopus-launches-new-scratchcard-with-even-more-prizes-up-for-grabs/) is available every Monday, and must be scratched before midnight. Scratchcards are chance-based, so even when one is available, it is not guaranteed to reveal a winning prize.

Data is refreshed every 60 minutes. The sensor is unavailable until data has been successfully retrieved; if a later request fails, the last successful data is retained while retrying.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor.

| Attribute | Type | Description |
|-----------|------|-------------|
| `starts_at` | `datetime` | The active session's start time |
| `ends_at` | `datetime` | The active session's end time |
| `session_external_reference` | `string` | The active session's external reference |
| `scratchcard_external_reference` | `string` | The scratchcard's external reference |
| `scratchcard_status` | `string` | The scratchcard's status, such as `PRIZE_CLAIMED` |
| `offer_slug` | `string` | The scratchcard offer's slug |
| `feature_display_text` | `string` | The scratchcard offer's display text |
| `prize_type` | `string` | The GraphQL type of the scratchcard prize |

Attributes are `null` when the corresponding data is not present.

## Octopus Power Down

These sensors are for [Octopus Saving Sessions](https://octopus.energy/saving-sessions/), branded as "Power Down" sessions.

### Power Down Calendar

`calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_power_down`

Read only [calendar](https://www.home-assistant.io/integrations/calendar) sensor to record power down (saving) sessions. Will be `on` when a power down session that the account has joined is active. Calendar events will be automatically added/removed by the integration when joined events are discovered.

Standard calendar attributes will indicate the current/next power down session.

!!! warning

    The sensor does not store past events indefinitely. Past events could be removed without notice.

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#saving-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

#### Automation Example

Below is an example of raising a persistent notification 5 minutes before a power down session starts.

```yaml
triggers:
- trigger: calendar
  entity_id: calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_power_down
  event: start
  offset: -00:05:00
actions:
- action: persistent_notification.create
  data:
    title: Power Down Session Starting
    message: >
      {% set minutes = ((state_attr(trigger.entity_id, 'end_time') | as_datetime - state_attr(trigger.entity_id, 'start_time') | as_datetime).seconds / 60) | round(0) | string %}
      {% set start_time = (state_attr(trigger.entity_id, 'start_time') | as_datetime).strftime('%H:%M') %}
      Power down session starts at {{ start_time }} for {{ minutes }} minutes.
```

### Power Down Events

`event.octopus_energy_{{ACCOUNT_ID}}_octoplus_power_down_events`

The state of this sensor states when the power down session events were last updated. The attributes of this sensor exposes the joined and available power down sessions.

| Attribute | Type | Description |
|-----------|------|-------------|
| `available_events` | `array` | The collection of power down session events that you haven't joined |
| `joined_events` | `array` | The collection of power down session events that you have joined. This will include upcoming and past events |

Each available event item will include the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `id` | `integer` | The id of the event |
| `code` | `string` | The event code of the event. This will be required to join via the [join service](../services.md#octopus_energyjoin_octoplus_power_down_session_event) |
| `start` | `datetime` | The date/time the event starts |
| `end` | `datetime` | The date/time the event starts |
| `duration_in_minutes` | `integer` | The duration of the event in minutes |
| `octopoints_per_kwh` | `integer` | The number of octopoints that are awarded per kwh saved during the event |

Each joined event item will include the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `id` | `integer` | The id of the event |
| `start` | `datetime` | The date/time the event starts |
| `end` | `datetime` | The date/time the event starts |
| `duration_in_minutes` | `integer` | The duration of the event in minutes |
| `rewarded_octopoints` | `integer` | The total number of octopoints that were awarded (if any or known) |
| `octopoints_per_kwh` | `integer` | The number of octopoints that are/were awarded per kwh saved during the event (if known) |

### Power Down Baseline

`sensor.octopus_energy_electricity_{{METER_SERIAL_NUMBER}}_{{MPAN_NUMBER}}_octoplus_power_down_baseline`

This will indicate the baseline consumption that you need to be below for the current 30 minute period of the current power down session or the first 30 minute period of the next power down session.

You can use the [current period consumption](./electricity.md#current-interval-accumulative-consumption) sensor (if available) to see how on track you are.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

!!! info

    An export variant of this sensor exists for export based meters.

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the current baseline applies |
| `end` | `datetime` | The end datetime the current baseline applies |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |
| `consumption_items` | `list` | The consumption that was used to calculate the baselines |
| `total_baseline` | `float` | The total baseline for the current power down session |
| `baselines` | `list` | The collection of baselines for the current power down session |

Each item within `consumption_items` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the consumption period |
| `end` | `datetime` | The end datetime the consumption period |
| `consumption` | `float` | The total consumption within the period in kWh |

Each item within `baselines` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the baseline period |
| `end` | `datetime` | The end datetime the baseline period |
| `baseline` | `float` | The consumption in kWh for the baseline period |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#saving-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

## Octopus Saving Sessions

These sensors are for [Octopus Saving Sessions](https://octopus.energy/saving-sessions/).

### Saving Sessions Calendar

`calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_saving_sessions`

Read only [calendar](https://www.home-assistant.io/integrations/calendar) sensor to record saving sessions. Will be `on` when a saving session that the account has joined is active. Calendar events will be automatically added/removed by the integration when joined events are discovered. 

Standard calendar attributes will indicate the current/next saving session.

!!! warning

    These sensors are superceded by the sensors in the [Octopus Power Down](#octopus-power-down) section above, and will be removed in **January 2027**. See [this ADR](../architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions.md) for more information. They will not be available for new accounts that are setup to avoid confusion for new users.

!!! warning

    The sensor does not store past events indefinitely. Past events could be removed without notice.

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#saving-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

#### Automation Example

Below is an example of raising a persistent notification 5 minutes before a saving session starts.

```yaml
triggers:
- trigger: calendar
  entity_id: calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_saving_sessions
  event: start
  offset: -00:05:00
actions:
- action: persistent_notification.create
  data:
    title: Saving Session Starting
    message: >
      {% set minutes = ((state_attr(trigger.entity_id, 'end_time') | as_datetime - state_attr(trigger.entity_id, 'start_time') | as_datetime).seconds / 60) | round(0) | string %}
      {% set start_time = (state_attr(trigger.entity_id, 'start_time') | as_datetime).strftime('%H:%M') %}
      Saving session starts at {{ start_time }} for {{ minutes }} minutes.
```

### Saving Session Events

`event.octopus_energy_{{ACCOUNT_ID}}_octoplus_saving_session_events`

The state of this sensor states when the saving session events were last updated. The attributes of this sensor exposes the joined and available saving sessions.

!!! warning

    These sensors are superceded by the sensors in the [Octopus Power Down](#octopus-power-down) section above, and will be removed in **January 2027**. See [this ADR](../architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions.md) for more information. They will not be available for new accounts that are setup to avoid confusion for new users.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor.

| Attribute | Type | Description |
|-----------|------|-------------|
| `available_events` | `array` | The collection of saving session events that you haven't joined |
| `joined_events` | `array` | The collection of saving session events that you have joined. This will include upcoming and past events |

Each available event item will include the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `id` | `integer` | The id of the event |
| `code` | `string` | The event code of the event. This will be required to join via the [join service](../services.md#octopus_energyjoin_octoplus_saving_session_event) |
| `start` | `datetime` | The date/time the event starts |
| `end` | `datetime` | The date/time the event starts |
| `duration_in_minutes` | `integer` | The duration of the event in minutes |
| `octopoints_per_kwh` | `integer` | The number of octopoints that are awarded per kwh saved during the event |

Each joined event item will include the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `id` | `integer` | The id of the event |
| `start` | `datetime` | The date/time the event starts |
| `end` | `datetime` | The date/time the event starts |
| `duration_in_minutes` | `integer` | The duration of the event in minutes |
| `rewarded_octopoints` | `integer` | The total number of octopoints that were awarded (if any or known) |
| `octopoints_per_kwh` | `integer` | The number of octopoints that are/were awarded per kwh saved during the event (if known) |

### Saving Session Baseline

`sensor.octopus_energy_electricity_{{METER_SERIAL_NUMBER}}_{{MPAN_NUMBER}}_octoplus_saving_session_baseline`

This will indicate the baseline consumption that you need to be below for the current 30 minute period of the current saving session or the first 30 minute period of the next saving session. 

!!! warning

    These sensors are superceded by the sensors in the [Octopus Power Down](#octopus-power-down) section above, and will be removed in **January 2027**. See [this ADR](../architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions.md) for more information. They will not be available for new accounts that are setup to avoid confusion for new users.

You can use the [current period consumption](./electricity.md#current-interval-accumulative-consumption) sensor (if available) to see how on track you are.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

!!! info

    An export variant of this sensor exists for export based meters.

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the current baseline applies |
| `end` | `datetime` | The end datetime the current baseline applies |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |
| `consumption_items` | `list` | The consumption that was used to calculate the baselines |
| `total_baseline` | `float` | The total baseline for the current saving session |
| `baselines` | `list` | The collection of baselines for the current saving session |

Each item within `consumption_items` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the consumption period |
| `end` | `datetime` | The end datetime the consumption period |
| `consumption` | `float` | The total consumption within the period in kWh |

Each item within `baselines` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the baseline period |
| `end` | `datetime` | The end datetime the baseline period |
| `baseline` | `float` | The consumption in kWh for the baseline period |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#saving-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

## Octopus Power Up

These sensors are for [Octopus Free Electricity](https://octopus.energy/free-electricity/), branded as "Power Up" sessions.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to these sensors. This is only applicable if you have signed up to [free electricity sessions](https://octopus.energy/free-electricity/). These sensors use public information supplied by https://github.com/BottlecapDave/OctopusEnergyApi.

### Weekend Happy Hours

[Weekend happy hours](https://octopus.energy/saving-sessions/weekend-happy-hours/) that you have joined are included in the power up sensors, but they are rewarded differently to other power up sessions.

| Event type | What is rewarded |
|------------|------------------|
| `TURN_UP` | Only the electricity you use above your baseline |
| `WEEKEND_HAPPY_HOUR` | All electricity you import during the hour, up to 16 kWh. There is no baseline |

You are charged your normal rate during a weekend happy hour, and the cost is credited to your account afterwards, usually within 14 business days. Anything you import over 16 kWh, as well as standing charges and gas, is charged as normal. The rate and cost sensors therefore do not change during a weekend happy hour.

Octopus Energy currently plan to end weekend happy hours on 14th February 2027. Please refer to the [terms and conditions](https://octopus.energy/Octoplus-terms-and-conditions/) for the latest information.

### Power Up Calendar

`calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_power_up`

Read only [calendar](https://www.home-assistant.io/integrations/calendar) sensor to record power up (free electricity) sessions. Will be `on` when a power up session is active. Calendar events will be automatically added/removed by the integration when events are discovered.

Standard calendar attributes will indicate the current/next power up session. The `description` is the event type reported by Octopus Energy (`TURN_UP` or [`WEEKEND_HAPPY_HOUR`](#weekend-happy-hours)), where known. Adjacent sessions are combined into one calendar event, which lists every type it covers (e.g. `WEEKEND_HAPPY_HOUR, TURN_UP`).

!!! warning

    The sensor does not store past events indefinitely. Past events could be removed without notice.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#free-electricity-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

#### Automation Example

Below is an example of raising a persistent notification 5 minutes before a power up session starts.

```yaml
triggers:
- trigger: calendar
  entity_id: calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_power_up
  event: start
  offset: -00:05:00
actions:
- action: persistent_notification.create
  data:
    title: Power Up Session Starting
    message: >
      {% set minutes = ((state_attr(trigger.entity_id, 'end_time') | as_datetime - state_attr(trigger.entity_id, 'start_time') | as_datetime).seconds / 60) | round(0) | string %}
      {% set start_time = (state_attr(trigger.entity_id, 'start_time') | as_datetime).strftime('%H:%M') %}
      Power up session starts at {{ start_time }} for {{ minutes }} minutes.
```

### Power Up Session Events

`event.octopus_energy_{{ACCOUNT_ID}}_octoplus_power_up_events`

The state of this sensor states when the power up session events were last updated. The attributes of this sensor exposes the past, present and future power up sessions.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

| Attribute | Type | Description |
|-----------|------|-------------|
| `events` | `array` | The collection of power up events |
| `available_events` | `array` | The collection of bookable power up events (e.g. weekend happy hours) that you haven't joined |

Each item in the `events` attribute will include the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `code` | `string` | The code of the event. |
| `start` | `datetime` | The date/time the event starts |
| `end` | `datetime` | The date/time the event starts |
| `duration_in_minutes` | `integer` | The duration of the event in minutes |

Each item in the `available_events` attribute will include the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `id` | `string` | The id of the event |
| `code` | `string` | The code of the event, used when joining the event |
| `start` | `datetime` | The date/time the event starts |
| `end` | `datetime` | The date/time the event ends |
| `duration_in_minutes` | `integer` | The duration of the event in minutes |
| `availability` | `string` | The remaining capacity of the event. Will be `AVAILABLE`, `LOW` or `FULL` |
| `token_cost` | `integer` | The number of [weekend happy hour tokens](#octoplus-weekend-happy-hour-tokens) required to join the event. This varies depending on wholesale market conditions |

### Power Up Baseline

`sensor.octopus_energy_electricity_{{METER_SERIAL_NUMBER}}_{{MPAN_NUMBER}}_octoplus_power_up_baseline`

This will indicate the baseline consumption that you need to be above for the current 30 minute period of the current power up session or the first 30 minute period of the next power up session. 

You can use the [current period consumption](./electricity.md#current-interval-accumulative-consumption) sensor (if available) to see how on track you are.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

!!! info

    An export variant of this sensor exists for export based meters.

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the current baseline applies |
| `end` | `datetime` | The end datetime the current baseline applies |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |
| `consumption_items` | `list` | The consumption that was used to calculate the baselines |
| `total_baseline` | `float` | The total baseline for the current power up session |
| `baselines` | `list` | The collection of baselines for the current power up session |

Each item within `consumption_items` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the consumption period |
| `end` | `datetime` | The end datetime the consumption period |
| `consumption` | `float` | The total consumption within the period in kWh |

Each item within `baselines` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the baseline period |
| `end` | `datetime` | The end datetime the baseline period |
| `baseline` | `float` | The consumption in kWh for the baseline period |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#free-electricity-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

## Octopus Free Electricity

These sensors are for [Octopus Free Electricity](https://octopus.energy/free-electricity/).

### Free Electricity Sessions Calendar

`calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_free_electricity_session`

Read only [calendar](https://www.home-assistant.io/integrations/calendar) sensor to record free electricity sessions. Will be `on` when a free electricity session is active. Calendar events will be automatically added/removed by the integration when events are discovered.

Standard calendar attributes will indicate the current/next saving session.

!!! warning

    These sensors are superceded by the sensors in the [Octopus Power Up](#octopus-power-up) section above, and will be removed in **January 2027**. See [this ADR](../architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions.md) for more information. They will not be available for new accounts that are setup to avoid confusion for new users.

!!! warning

    The sensor does not store past events indefinitely. Past events could be removed without notice.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor. This is only applicable if you have signed up to [free electricity sessions](https://octopus.energy/free-electricity/). This sensor uses public information supplied by https://github.com/BottlecapDave/OctopusEnergyApi.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#free-electricity-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

#### Automation Example

Below is an example of raising a persistent notification 5 minutes before a free electricity session starts.

```yaml
triggers:
- trigger: calendar
  entity_id: calendar.octopus_energy_{{ACCOUNT_ID}}_octoplus_free_electricity_session
  event: start
  offset: -00:05:00
actions:
- action: persistent_notification.create
  data:
    title: Free Electricity Session Starting
    message: >
      {% set minutes = ((state_attr(trigger.entity_id, 'end_time') | as_datetime - state_attr(trigger.entity_id, 'start_time') | as_datetime).seconds / 60) | round(0) | string %}
      {% set start_time = (state_attr(trigger.entity_id, 'start_time') | as_datetime).strftime('%H:%M') %}
      Free electricity session starts at {{ start_time }} for {{ minutes }} minutes.
```

### Free Electricity Session Events

`event.octopus_energy_{{ACCOUNT_ID}}_octoplus_free_electricity_session_events`

The state of this sensor states when the free electricity session events were last updated. The attributes of this sensor exposes the past, present and future free electricity sessions.

!!! warning

    These sensors are superceded by the sensors in the [Octopus Power Up](#octopus-power-up) section above, and will be removed in **January 2027**. See [this ADR](../architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions.md) for more information. They will not be available for new accounts that are setup to avoid confusion for new users.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor. This is only applicable if you have signed up to [free electricity sessions](https://octopus.energy/free-electricity/). This sensor uses public information supplied by https://github.com/BottlecapDave/OctopusEnergyApi.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

| Attribute | Type | Description |
|-----------|------|-------------|
| `events` | `array` | The collection of free electricity events |

Each item in the `events` attribute will include the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `code` | `string` | The code of the event. |
| `start` | `datetime` | The date/time the event starts |
| `end` | `datetime` | The date/time the event starts |
| `duration_in_minutes` | `integer` | The duration of the event in minutes |

### Free Electricity Session Baseline

`sensor.octopus_energy_electricity_{{METER_SERIAL_NUMBER}}_{{MPAN_NUMBER}}_octoplus_free_electricity_session_baseline`

This will indicate the baseline consumption that you need to be above for the current 30 minute period of the current free electricity session or the first 30 minute period of the next free electricity session. 

You can use the [current period consumption](./electricity.md#current-interval-accumulative-consumption) sensor (if available) to see how on track you are.

!!! warning

    These sensors are superceded by the sensors in the [Octopus Power Up](#octopus-power-up) section above, and will be removed in **January 2027**. See [this ADR](../architecture_decision_records/0004_rename_saving_sessions_free_electricity_sessions.md) for more information. They will not be available for new accounts that are setup to avoid confusion for new users.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor. This is only applicable if you have signed up to [free electricity sessions](https://octopus.energy/free-electricity/). This sensor uses public information supplied by https://github.com/BottlecapDave/OctopusEnergyApi.

!!! note
    This is [disabled by default](../faq.md#there-are-entities-that-are-disabled-why-are-they-disabled-and-how-do-i-enable-them). 

!!! info

    An export variant of this sensor exists for export based meters.

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the current baseline applies |
| `end` | `datetime` | The end datetime the current baseline applies |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |
| `consumption_items` | `list` | The consumption that was used to calculate the baselines |
| `total_baseline` | `float` | The total baseline for the current saving session |
| `baselines` | `list` | The collection of baselines for the current saving session |

Each item within `consumption_items` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the consumption period |
| `end` | `datetime` | The end datetime the consumption period |
| `consumption` | `float` | The total consumption within the period in kWh |

Each item within `baselines` consists of the following attributes

| Attribute | Type | Description |
|-----------|------|-------------|
| `start` | `datetime` | The start datetime the baseline period |
| `end` | `datetime` | The end datetime the baseline period |
| `baseline` | `float` | The consumption in kWh for the baseline period |
| `is_incomplete_calculation` | `bool` | Determines if the calculation is based on the full set or partial set of data |

!!! info

    You can use the [data_last_retrieved sensor](./diagnostics.md#free-electricity-sessions-data-last-retrieved) to determine when the underlying data was last retrieved from the OE servers.

## Octoplus Weekend Happy Hour Tokens

`sensor.octopus_energy_{{ACCOUNT_ID}}_octoplus_weekend_happy_hour_tokens`

Determines your current weekend happy hour token balance. Tokens are earned by taking part in power down sessions, and are spent to join weekend happy hour events. The number of tokens required to join an event varies, and is exposed via the `token_cost` attribute of the available events on the [power up session events](#power-up-session-events) entity.

!!! note
    This will only be available if you have enrolled into Octoplus. Once enrolled, reload the integration to gain access to this sensor.

## Octoplus Weekend Happy Hours (Deprecated)

`sensor.octopus_energy_{{ACCOUNT_ID}}_octoplus_weekend_happy_hours`

Determines the current number of weekend happy hours available for use, assuming each hour costs two tokens.

| Attribute | Type | Description |
|-----------|------|-------------|
| `token_balance` | `integer` | Your current weekend happy hour token balance. This is the same value as the [weekend happy hour tokens](#octoplus-weekend-happy-hour-tokens) sensor, and is provided so existing automations can transition to the token balance |

!!! warning
    This sensor is superceded by the [weekend happy hour tokens](#octoplus-weekend-happy-hour-tokens) sensor, as weekend happy hours no longer always cost two tokens, and will be removed in **March 2027**. See [this ADR](../architecture_decision_records/0005_weekend_happy_hours_token_balance.md) for more information. It will not be available for new accounts that are setup to avoid confusion for new users.

## Services

There are some services available relating to these entities that you might find useful. They can be found in the [services docs](../services.md#octoplus).

