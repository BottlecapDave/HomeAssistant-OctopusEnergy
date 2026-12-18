from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import Unauthorized, UnknownUser


async def async_ensure_admin_user(hass: HomeAssistant, context: Context | None):
  """
  Raises an error if the context belongs to a user that isn't an admin.

  This mirrors HA's async_register_admin_service, which can't be used for entity services. Calls without
  a user (e.g. automations) are allowed, matching HA's behaviour.
  """
  if context is None or context.user_id is None:
    return

  user = await hass.auth.async_get_user(context.user_id)
  if user is None:
    raise UnknownUser(context=context)

  if user.is_admin == False:
    raise Unauthorized(context=context)
