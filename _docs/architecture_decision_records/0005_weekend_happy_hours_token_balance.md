# 0005 - Replace weekend happy hours sensor with weekend happy hour tokens sensor

## Status
Accepted

## Context

The integration provides a sensor indicating how many weekend happy hours are available, which was calculated by assuming that each weekend happy hour costs two tokens.

As of November 2026, Octopus Energy have changed how weekend happy hours work, where the number of tokens required to book a weekend happy hour now varies depending on wholesale market conditions. While two tokens per hour is the target, some events may cost more. Because of this, the number of available hours can no longer be accurately determined from the token balance alone.

The Octopus Energy API now exposes the number of tokens required to book each event.

## Decision

A new sensor will be provided which exposes the raw weekend happy hour token balance. The number of tokens required to book each available weekend happy hour event will be exposed via the `token_cost` attribute of the available events on the power up events entity.

The existing weekend happy hours sensor will continue to be available until **March 2027** when it will be removed, to ease with the transition.

Existing accounts which have the weekend happy hours sensor will be notified of the change via a HA repair notice.

New accounts which are setup will only have access to the new sensor and will not receive the HA repair notice to avoid confusion to new users.

The weekend happy hour blueprints will be updated to use the token balance, only joining events that can be afforded and favouring events with the lowest token cost by default. To allow existing automations which reference the deprecated sensor to continue to work, the deprecated sensor will expose the token balance via a `token_balance` attribute, which the blueprints will use when present.

## Consequences

### Positive
- Users can accurately see their token balance and how many tokens each event requires
- Automations can avoid or target events with a higher token cost

### Negative
- Users using the deprecated sensor will need to update all references to the new sensor
