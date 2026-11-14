from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.restore_state import StoredState, async_get
from .const import _LOGGER


def get_last_entity_state(hass: HomeAssistant, entity_id: str) -> StoredState | None:
    if hass is None or entity_id is None:
        # Return None if this entity isn't added to hass yet
        _LOGGER.warning(  # type: ignore[unreachable]
            "Cannot get last state. Original Entity not added to hass"
        )

        return None

    data = async_get(hass)
    if hasattr(data, "async_get_stored_state"):
        # Home Assistant 2026.11+: states are indexed by entity registry id.
        return data.async_get_stored_state(entity_id)

    # Home Assistant < 2026.11
    return data.last_states.get(entity_id)


def get_current_entity_state(hass: HomeAssistant, entity_id: str) -> State | None:
    if hass is None or entity_id is None:
        # Return None if this entity isn't added to hass yet
        _LOGGER.warning(  # type: ignore[unreachable]
            "Cannot get current state. Original Entity not added to hass"
        )

        return None

    return hass.states.get(entity_id)


class BaseTIEntity(Entity):
    def __init__(self) -> None:
        Entity.__init__(self)

        self._logger = _LOGGER
        self._sdebug: bool = False

    def _debug_log(self, msg: str, *args, **kwargs) -> None:
        self._logger.debug(f"[{self.entity_id}] {msg}", *args, **kwargs)

    def _sdebug_log(self, msg: str, *args, **kwargs) -> None:
        self._logger.debug(
            f"[{self.entity_id}] {msg}", *args, **kwargs
        ) if self._sdebug else None

    def _info_log(self, msg: str, *args, **kwargs) -> None:
        self._logger.info(f"[{self.entity_id}] {msg}", *args, **kwargs)

    def _warning_log(self, msg: str, *args, **kwargs) -> None:
        self._logger.warning(f"[{self.entity_id}] {msg}", *args, **kwargs)

    def _error_log(self, msg: str, *args, **kwargs) -> None:
        self._logger.error(f"[{self.entity_id}] {msg}", *args, **kwargs)
