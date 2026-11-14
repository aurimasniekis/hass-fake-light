"""The Fake Light integration."""
from __future__ import annotations

from datetime import timedelta
from typing import Mapping, Any

import voluptuous as vol

import homeassistant.helpers.config_validation as cv
from homeassistant.components.light import (
    DOMAIN as LIGHT_DOMAIN,
    LightEntity,
    PLATFORM_SCHEMA,
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_COLOR_MODE,
    ColorMode,
    ATTR_BRIGHTNESS,
    ATTR_RGBWW_COLOR,
    ATTR_RGBW_COLOR,
    ATTR_RGB_COLOR,
    ATTR_HS_COLOR,
    ATTR_XY_COLOR,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_MAX_COLOR_TEMP_KELVIN,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    LightEntityFeature,
    ATTR_EFFECT_LIST,
    brightness_supported,
    ATTR_TRANSITION,
)
from homeassistant.const import (
    CONF_ENTITY_ID,
    ATTR_SUPPORTED_FEATURES,
    STATE_ON,
    STATE_OFF,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    ATTR_ENTITY_ID,
)
from homeassistant.core import (
    HomeAssistant,
    State,
    split_entity_id,
    CALLBACK_TYPE,
    Event,
    callback,
)
from homeassistant.helpers import entity_registry as er, entity_platform
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.restore_state import RestoreEntity, StoredState
from homeassistant.helpers.typing import DiscoveryInfoType, ConfigType
from .const import (
    ATTR_SYNCED_ATTRIBUTES,
    ATTR_STORE_RESTORED,
    ATTR_INHERIT_INITIAL_VALUES,
    ATTR_STORE,
    ATTR_INITIAL_VALUES_FOUND,
    ATTR_INITIALIZED,
    ATTR_TRACK_ORIGINAL_LIGHT_FEATURES,
    SERVICE_APPLY_TO_ORIGINAL,
)
from .utils import get_current_entity_state, get_last_entity_state, BaseTIEntity

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_ENTITY_ID): cv.entity_id,
        vol.Optional("suffix"): vol.Any(
            cv.string, vol.All(cv.ensure_list, [cv.string])
        ),
        vol.Optional("unique_id"): cv.string,
        vol.Optional("name"): cv.string,
        vol.Optional("synced_attributes"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("track_original_light_features"): cv.boolean,
    }
)

ATTR_IS_ON = "is_on"

STORE_ATTRIBUTES = [
    ATTR_BRIGHTNESS,
    ATTR_COLOR_MODE,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT_LIST,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    ATTR_MAX_COLOR_TEMP_KELVIN,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ATTR_RGBW_COLOR,
    ATTR_RGBWW_COLOR,
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_SUPPORTED_FEATURES,
    ATTR_XY_COLOR,
]

STORE_ON_ATTRIBUTES = [
    ATTR_BRIGHTNESS,
    ATTR_COLOR_MODE,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_HS_COLOR,
    ATTR_RGB_COLOR,
    ATTR_RGBW_COLOR,
    ATTR_RGBWW_COLOR,
    ATTR_XY_COLOR,
]

ORIGINAL_ENTITY_ATTRIBUTE_SYNC = [
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_SUPPORTED_FEATURES,
    ATTR_EFFECT_LIST,
    ATTR_MIN_COLOR_TEMP_KELVIN,
    ATTR_MAX_COLOR_TEMP_KELVIN,
]

INHERIT_INITIAL_VALUES_ATTRIBUTES = [ATTR_COLOR_MODE, ATTR_IS_ON]

ORIGINAL_ENTITY_FEATURES = [
    ATTR_SUPPORTED_COLOR_MODES,
    ATTR_SUPPORTED_FEATURES,
]

ORIGINAL_ENTITY_COLOR_MODE_FEATURES = {
    ColorMode.COLOR_TEMP: [
        ATTR_MIN_COLOR_TEMP_KELVIN,
        ATTR_MAX_COLOR_TEMP_KELVIN,
    ],
}

IGNORED_RESTORE_ATTRIBUTES = [
    ATTR_SYNCED_ATTRIBUTES,
    ATTR_STORE_RESTORED,
    ATTR_INHERIT_INITIAL_VALUES,
    ATTR_TRACK_ORIGINAL_LIGHT_FEATURES,
]


def _as_color_mode(value: Any) -> ColorMode | None:
    """Convert a stored/restored color mode value to Home Assistant ColorMode."""
    if value is None:
        return None

    if isinstance(value, ColorMode):
        return value

    try:
        return ColorMode(value)
    except (TypeError, ValueError):
        return None


def _as_color_mode_set(value: Any) -> set[ColorMode]:
    """Convert a stored/restored supported_color_modes value to a ColorMode set."""
    if not value:
        return {ColorMode.ONOFF}

    modes: set[ColorMode] = set()

    for mode in value:
        converted = _as_color_mode(mode)
        if converted and converted != ColorMode.UNKNOWN:
            modes.add(converted)

    if not modes:
        return {ColorMode.ONOFF}

    # Brightness must not be combined with richer color modes.
    # For RGB/HS/XY/RGBW/RGBWW/COLOR_TEMP lights, brightness support is implicit.
    if len(modes) > 1 and ColorMode.BRIGHTNESS in modes:
        modes.remove(ColorMode.BRIGHTNESS)

    return modes


def collect_turn_on_attributes(
    attributes: dict[str, Any],
    supported_color_modes: list[ColorMode] | set[ColorMode] | None = None,
) -> dict[str, Any]:
    result = {}

    color_mode = _as_color_mode(attributes.get(ATTR_COLOR_MODE)) or ColorMode.UNKNOWN
    supported = _as_color_mode_set(
        supported_color_modes or attributes.get(ATTR_SUPPORTED_COLOR_MODES)
    )

    if brightness_supported(supported):
        if ATTR_BRIGHTNESS in attributes:
            result[ATTR_BRIGHTNESS] = attributes[ATTR_BRIGHTNESS]

    if color_mode == ColorMode.COLOR_TEMP:
        if ATTR_COLOR_TEMP_KELVIN in attributes:
            result[ATTR_COLOR_TEMP_KELVIN] = attributes[ATTR_COLOR_TEMP_KELVIN]
    elif color_mode == ColorMode.HS:
        if ATTR_HS_COLOR in attributes:
            result[ATTR_HS_COLOR] = attributes[ATTR_HS_COLOR]
    elif color_mode == ColorMode.RGB:
        if ATTR_RGB_COLOR in attributes:
            result[ATTR_RGB_COLOR] = attributes[ATTR_RGB_COLOR]
    elif color_mode == ColorMode.RGBW:
        if ATTR_RGBW_COLOR in attributes:
            result[ATTR_RGBW_COLOR] = attributes[ATTR_RGBW_COLOR]
    elif color_mode == ColorMode.RGBWW:
        if ATTR_RGBWW_COLOR in attributes:
            result[ATTR_RGBWW_COLOR] = attributes[ATTR_RGBWW_COLOR]
    elif color_mode == ColorMode.XY:
        if ATTR_XY_COLOR in attributes:
            result[ATTR_XY_COLOR] = attributes[ATTR_XY_COLOR]

    if ATTR_EFFECT in attributes:
        result[ATTR_EFFECT] = attributes[ATTR_EFFECT]

    return result


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the Fake Light platform."""

    original_entity_id = config.get(CONF_ENTITY_ID)

    registry = er.async_get(hass)

    entity_id = er.async_validate_entity_id(registry, original_entity_id)

    suffixes = config.get("suffix", [])
    unique_id = config.get("unique_id")
    name = config.get("name")
    track_original_light_features = config.get("track_original_light_features")
    synced_attributes = config.get("synced_attributes")
    inherit_initial_values = config.get("inherit_initial_values")
    initial_attrs = config.get("initial_attrs")

    # If suffix is a string, wrap it in a list for consistent handling.
    if isinstance(suffixes, str):
        suffixes = [suffixes]

    # If suffixes empty add "_mimic".
    if not suffixes:
        suffixes = ["_fake"]

    async_add_entities(
        [
            FakeLight(
                hass,
                entity_id,
                suffix,
                (unique_id + suffix) if unique_id else None,
                (name + suffix) if name else None,
                None,
                track_original_light_features,
                synced_attributes,
                inherit_initial_values,
                initial_attrs,
            )
            for suffix in suffixes
        ]
    )

    platform = entity_platform.current_platform.get()
    platform.async_register_entity_service(
        name=SERVICE_APPLY_TO_ORIGINAL,
        schema=vol.Schema(
            {
                vol.Required("entity_id"): cv.entity_ids,
                vol.Optional("transition"): cv.positive_float,
            }
        ),
        func="apply_to_original_entity",
    )


class FakeLight(LightEntity, RestoreEntity, BaseTIEntity):
    def __init__(
        self,
        hass: HomeAssistant,
        original_entity_id: str,
        suffix: str,
        unique_id: str | None = None,
        name: str | None = None,
        device_info: DeviceInfo | None = None,
        track_original_light_features: bool | None = None,
        synced_attributes: list[str] | None = None,
        inherit_initial_values: list[str] | None = None,
        initial_attrs: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()

        self._hass = hass
        self._original_entity_id = original_entity_id
        self._suffix = suffix
        self.entity_id = f"light.{split_entity_id(self._original_entity_id)[1]}{suffix}"
        self._attr_unique_id = unique_id or f"{self._original_entity_id}{suffix}"
        self._attr_name = name
        self._attr_device_info = device_info
        self._attr_available = False

        # Required modern Home Assistant light attributes.
        self._attr_is_on: bool = False
        self._attr_supported_color_modes: set[ColorMode] = {ColorMode.ONOFF}
        self._attr_color_mode: ColorMode | None = None

        # Store attributes.
        self._attr_store_brightness: int | None = None
        self._attr_store_color_mode: ColorMode | str | None = None
        self._attr_store_color_temp: int | None = None
        self._attr_store_color_temp_kelvin: int | None = None
        self._attr_store_effect_list: list[str] | None = None
        self._attr_store_effect: str | None = None
        self._attr_store_hs_color: tuple[float, float] | None = None
        self._attr_store_max_color_temp_kelvin: int | None = None
        self._attr_store_min_color_temp_kelvin: int | None = None
        self._attr_store_rgb_color: tuple[int, int, int] | None = None
        self._attr_store_rgbw_color: tuple[int, int, int, int] | None = None
        self._attr_store_rgbww_color: tuple[int, int, int, int, int] | None = None
        self._attr_store_supported_color_modes: set[ColorMode] | set[str] | None = None
        self._attr_store_supported_features: LightEntityFeature = LightEntityFeature(0)
        self._attr_store_xy_color: tuple[float, float] | None = None

        # Config attributes.
        self._attr_track_original_light_features = (
            track_original_light_features or False
        )
        self._attr_inherit_initial_values: list[str] = [
            *INHERIT_INITIAL_VALUES_ATTRIBUTES,
            *(inherit_initial_values or []),
        ]

        self._attr_synced_attributes = [
            *ORIGINAL_ENTITY_ATTRIBUTE_SYNC,
            *(synced_attributes or []),
        ]

        # State attributes.
        self._attr_store_restored: bool = False
        self._attr_initial_values_found: bool = False
        self._attr_initialized: bool = False

        self._original_entity_state_before_off: State | StoredState | None = None

        self._original_entity_state: State | None = None
        self._original_entity_last_state: StoredState | None = None

        self._timer_initial_setup: CALLBACK_TYPE | None = None
        self._state_change_listener: CALLBACK_TYPE | None = None

        if initial_attrs:
            for k, v in initial_attrs.items():
                setattr(self, f"_{k}", v)

        self._entity_component_unrecorded_attributes = frozenset(
            {
                ATTR_SUPPORTED_COLOR_MODES,
                ATTR_EFFECT_LIST,
                ATTR_MIN_COLOR_TEMP_KELVIN,
                ATTR_MAX_COLOR_TEMP_KELVIN,
                ATTR_STORE_RESTORED,
                ATTR_INITIAL_VALUES_FOUND,
                ATTR_INHERIT_INITIAL_VALUES,
                ATTR_SYNCED_ATTRIBUTES,
                ATTR_TRACK_ORIGINAL_LIGHT_FEATURES,
                ATTR_STORE,
            }
        )

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        """Return supported color modes.

        Required by modern Home Assistant.
        """
        return _as_color_mode_set(self._attr_supported_color_modes)

    @property
    def color_mode(self) -> ColorMode | None:
        """Return current active color mode.

        Required by modern Home Assistant.
        """
        if not self._attr_is_on:
            return None

        mode = _as_color_mode(self._attr_color_mode)
        supported = self.supported_color_modes

        if mode in supported:
            return mode

        # Infer a valid active color mode from currently stored attributes.
        if ColorMode.RGBWW in supported and self._attr_rgbww_color is not None:
            return ColorMode.RGBWW
        if ColorMode.RGBW in supported and self._attr_rgbw_color is not None:
            return ColorMode.RGBW
        if ColorMode.RGB in supported and self._attr_rgb_color is not None:
            return ColorMode.RGB
        if ColorMode.HS in supported and self._attr_hs_color is not None:
            return ColorMode.HS
        if ColorMode.XY in supported and self._attr_xy_color is not None:
            return ColorMode.XY
        if ColorMode.COLOR_TEMP in supported and self._attr_color_temp_kelvin is not None:
            return ColorMode.COLOR_TEMP
        if ColorMode.BRIGHTNESS in supported:
            return ColorMode.BRIGHTNESS

        return next(iter(supported), ColorMode.ONOFF)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        result = super().extra_state_attributes or {}

        result[ATTR_SYNCED_ATTRIBUTES] = self._attr_synced_attributes
        result[ATTR_STORE_RESTORED] = self._attr_store_restored
        result[ATTR_INHERIT_INITIAL_VALUES] = self._attr_inherit_initial_values
        result[ATTR_INITIAL_VALUES_FOUND] = self._attr_initial_values_found
        result[ATTR_INITIALIZED] = self._attr_initialized
        result[
            ATTR_TRACK_ORIGINAL_LIGHT_FEATURES
        ] = self._attr_track_original_light_features

        result[ATTR_STORE] = {}
        for attr in STORE_ATTRIBUTES:
            v = getattr(self, "_attr_store_" + attr)
            if v is not None:
                result[ATTR_STORE][attr] = v

        return result

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        if last_state := await self.async_get_last_state():
            self._sdebug_log("Last state: %s", last_state)

            self._restore_stored_state(last_state)

        self._original_entity_state = get_current_entity_state(
            self._hass, self._original_entity_id
        )

        self._original_entity_last_state = get_last_entity_state(
            self._hass, self._original_entity_id
        )

        self._original_entity_state_before_off = (
            self._original_entity_state or self._original_entity_last_state
        )

        if self._attr_initialized:
            self._debug_log("Already initialized, skipping setup")
            self._attr_available = True
        else:
            await self._async_initial_setup()

        await self._load_original_entity_features()

        self._state_change_listener = async_track_state_change_event(
            self._hass,
            self._original_entity_id,
            self._async_listen_original_entity_state_change,
        )

        def on_remove() -> None:
            if self._state_change_listener:
                self._state_change_listener()
                self._state_change_listener = None

            if self._timer_initial_setup:
                self._timer_initial_setup()
                self._timer_initial_setup = None

        self.async_on_remove(on_remove)

    async def _async_initial_setup(self) -> None:
        self._debug_log(
            "Initial setup, looking for original entity features to inherit"
        )

        self._initial_setup_find_features()

    def _initial_setup_find_features(self) -> None:
        found_all = True
        features = [*ORIGINAL_ENTITY_FEATURES]
        supported_color_modes = _as_color_mode_set(
            self._original_entity_attr(ATTR_SUPPORTED_COLOR_MODES)
        )

        for color_mode in supported_color_modes:
            if color_mode in ORIGINAL_ENTITY_COLOR_MODE_FEATURES:
                features.extend(ORIGINAL_ENTITY_COLOR_MODE_FEATURES[color_mode])

        for attr in features:
            self._sdebug_log("Looking for original entity feature: %s", attr)

            v = self._original_entity_attr(attr)
            if v is not None:
                self._sdebug_log("Found original entity feature: %s = %s", attr, v)
                self._set_attr(attr, v)
            else:
                self._debug_log("Original entity feature not found: %s", attr)
                found_all = False

        if found_all:
            self._debug_log("Found all original entity features. Initial setup done")
            self._attr_initialized = True
            self._attr_available = True

        self.async_schedule_update_ha_state()

    @callback
    def _initial_setup_find_features_timer(self, _) -> None:
        self._sdebug_log("Trying to find original entity features")
        self._initial_setup_find_features()

        if self._attr_initialized and self._timer_initial_setup:
            self._timer_initial_setup()
            self._timer_initial_setup = None

    async def async_original_entity_state_changed(self) -> None:
        pass

    async def _async_listen_original_entity_state_change(self, event: Event) -> None:
        prev_state: State | None = event.data.get("old_state")
        new_state: State | None = event.data.get("new_state")
        if new_state is None:
            return

        self._original_entity_state = new_state

        if not self._attr_initialized:
            self._sdebug_log("Original entity state changed, looking for features")
            self._initial_setup_find_features()

        if not self._attr_initialized and self._timer_initial_setup is None:
            self._debug_log(
                "Initial features still not available, setting timer to retry"
            )
            self._timer_initial_setup = async_track_time_interval(
                self._hass,
                self._initial_setup_find_features_timer,
                timedelta(seconds=5),
            )

        await self._load_original_entity_features()
        await self._async_track_original_entity_attributes()

        if prev_state and prev_state.state != new_state.state:
            if new_state.state != STATE_ON:
                self._original_entity_state_before_off = prev_state
            else:
                self._original_entity_state_before_off = new_state

        self.async_schedule_update_ha_state()
        await self.async_original_entity_state_changed()

    async def _load_original_entity_features(self) -> None:
        if self._original_entity_state is None:
            if self._original_entity_last_state is None:
                self._warning_log(
                    "Original entity state not found: %s", self._original_entity_id
                )
                return

            for attr in self._attr_synced_attributes:
                if attr in self._original_entity_last_state.state.attributes:
                    v = self._original_entity_last_state.state.attributes[attr]
                    if v is not None:
                        self._set_attr(attr, v)
        else:
            for attr in self._attr_synced_attributes:
                if attr in self._original_entity_state.attributes:
                    v = self._original_entity_state.attributes[attr]
                    if v is not None:
                        self._set_attr(attr, v)

        if not self._attr_initial_values_found:
            self._inherit_initial_values_check()

    def _inherit_initial_values_check(self) -> None:
        found_values = []

        for attr in self._attr_inherit_initial_values:
            v = getattr(self, attr)

            self._sdebug_log("Found initial value %s = %s", attr, v)

            if v is None:
                v = self._original_entity_attr(attr)
                if v is not None:
                    self._sdebug_log("Inherited initial value %s = %s", attr, v)

                    self._set_attr(attr, v)
                    found_values.append(attr)
            else:
                found_values.append(attr)

        if len(found_values) == len(self._attr_inherit_initial_values):
            self._attr_initial_values_found = True

        if not self.state and self._original_entity_state:
            self._attr_is_on = self._original_entity_state.state == STATE_ON

        self.async_schedule_update_ha_state()

    async def _async_track_original_entity_attributes(self) -> None:
        for attr in self._attr_synced_attributes:
            v = self._original_entity_attr(attr)
            if v is None:
                continue

            if attr in STORE_ON_ATTRIBUTES:
                if self._attr_is_on:
                    self._set_attr(attr, v)
                else:
                    setattr(self, "_attr_store_" + attr, v)
            elif attr in STORE_ATTRIBUTES:
                self._set_attr(attr, v)
            else:
                setattr(self, "_attr_" + attr, v)

    def _set_attr(self, attr: str, value: Any) -> None:
        if attr == ATTR_SUPPORTED_COLOR_MODES:
            value = _as_color_mode_set(value)
        elif attr == ATTR_COLOR_MODE:
            value = _as_color_mode(value)

        v = getattr(self, attr)

        if v == value:
            return

        self._sdebug_log(
            "Set attribute (%s) to (%s) previous value (%s)", attr, value, v
        )

        setattr(self, "_attr_" + attr, value)

        if attr in STORE_ATTRIBUTES:
            setattr(self, "_attr_store_" + attr, value)

    def _restore_stored_state(self, last_state: State | None) -> None:
        if last_state:
            self._sdebug_log("Restoring state: %s", last_state)

            self._attr_is_on = last_state.state == STATE_ON

            for attr, value in last_state.attributes.items():
                if value is None or attr in IGNORED_RESTORE_ATTRIBUTES:
                    continue

                if attr == ATTR_STORE:
                    for a in STORE_ATTRIBUTES:
                        if a in value:
                            restored_value = value[a]
                            if a == ATTR_SUPPORTED_COLOR_MODES:
                                restored_value = _as_color_mode_set(restored_value)
                            elif a == ATTR_COLOR_MODE:
                                restored_value = _as_color_mode(restored_value)

                            setattr(self, "_attr_store_" + a, restored_value)

                        if self._attr_is_on and a in STORE_ON_ATTRIBUTES and a in value:
                            restored_value = value[a]
                            if a == ATTR_COLOR_MODE:
                                restored_value = _as_color_mode(restored_value)

                            setattr(self, "_attr_" + a, restored_value)

                    continue

                self._sdebug_log(
                    "Previous state attribute (%s) state (%s)", attr, value
                )

                if hasattr(self, "_attr_" + attr):
                    if attr == ATTR_SUPPORTED_COLOR_MODES:
                        value = _as_color_mode_set(value)
                    elif attr == ATTR_COLOR_MODE:
                        value = _as_color_mode(value)

                    setattr(self, "_attr_" + attr, value)

                    self._sdebug_log("Restored attribute (%s) to (%s)", attr, value)

            self._attr_store_restored = True

            self.async_schedule_update_ha_state()
        else:
            self._debug_log("No previous stored state found")

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._attr_is_on = True

        self._debug_log("Turn on with: %s", kwargs)

        for attr in STORE_ON_ATTRIBUTES:
            v = self._store_attr(attr)
            if v is not None:
                self._sdebug_log(
                    "Turn On Set attribute (%s) to (%s) from stored state", attr, v
                )
                setattr(self, "_attr_" + attr, v)

        props = {}
        for k, v in kwargs.items():
            if k in self._attr_synced_attributes:
                self._sdebug_log("Ignoring synced attribute (%s)", k)
                continue

            props[k] = v
            if k in STORE_ATTRIBUTES:
                setattr(self, "_attr_store_" + k, v)

        color_mode: ColorMode | None = None

        if ATTR_BRIGHTNESS in props:
            self._set_attr(ATTR_BRIGHTNESS, props[ATTR_BRIGHTNESS])

            if (
                ColorMode.BRIGHTNESS in self.supported_color_modes
                and (
                    not self._attr_color_mode
                    or self._attr_color_mode == ColorMode.UNKNOWN
                    or self._attr_color_mode == ColorMode.ONOFF
                )
            ):
                color_mode = ColorMode.BRIGHTNESS

        if ATTR_RGBWW_COLOR in props:
            self._set_attr(ATTR_RGBWW_COLOR, props[ATTR_RGBWW_COLOR])
            color_mode = ColorMode.RGBWW
        if ATTR_RGBW_COLOR in props:
            self._set_attr(ATTR_RGBW_COLOR, props[ATTR_RGBW_COLOR])
            color_mode = ColorMode.RGBW
        if ATTR_RGB_COLOR in props:
            self._set_attr(ATTR_RGB_COLOR, props[ATTR_RGB_COLOR])
            color_mode = ColorMode.RGB
        if ATTR_HS_COLOR in props:
            self._set_attr(ATTR_HS_COLOR, props[ATTR_HS_COLOR])
            color_mode = ColorMode.HS
        if ATTR_XY_COLOR in props:
            self._set_attr(ATTR_XY_COLOR, props[ATTR_XY_COLOR])
            color_mode = ColorMode.XY
        if ATTR_COLOR_TEMP_KELVIN in props:
            self._set_attr(ATTR_COLOR_TEMP_KELVIN, props[ATTR_COLOR_TEMP_KELVIN])
            color_mode = ColorMode.COLOR_TEMP
        if ATTR_EFFECT in props:
            self._set_attr(ATTR_EFFECT, props[ATTR_EFFECT])

        if color_mode:
            self._set_attr(ATTR_COLOR_MODE, color_mode)

        self.async_schedule_update_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._attr_is_on = False

        for attr in STORE_ON_ATTRIBUTES:
            setattr(self, "_attr_" + attr, None)

        self.async_schedule_update_ha_state()

    async def async_original_turn_on(self, **kwargs: Any) -> None:
        self._debug_log(f"Turning on original entity with params: {kwargs}")

        await self._hass.services.async_call(
            LIGHT_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: self._original_entity_id, **kwargs},
        )

    async def async_original_turn_off(self, **kwargs: Any) -> None:
        self._debug_log(f"Turning off original entity with params: {kwargs}")

        await self._hass.services.async_call(
            LIGHT_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: self._original_entity_id, **kwargs},
        )

    def _store_attr(self, attr: str) -> Any:
        return getattr(self, "_attr_store_" + attr)

    def _original_entity_attr(self, attr: str) -> Any:
        if self._original_entity_state:
            if attr in self._original_entity_state.attributes:
                v = self._original_entity_state.attributes[attr]
                if v is not None:
                    return v

        if self._original_entity_last_state:
            if attr in self._original_entity_last_state.state.attributes:
                v = self._original_entity_last_state.state.attributes[attr]
                if v is not None:
                    return v

        return None

    def _state_attributes_for_before_off(self) -> Mapping[str, Any]:
        """Return attributes from the saved before-off state.

        Handles both normal State and RestoreEntity StoredState objects.
        """
        if self._original_entity_state_before_off is None:
            return {}

        if isinstance(self._original_entity_state_before_off, State):
            return self._original_entity_state_before_off.attributes

        return self._original_entity_state_before_off.state.attributes

    async def apply_to_original_entity(self, transition: float | None = None) -> None:
        self._debug_log("Applying changes to original entity")

        params = {}

        if transition:
            params[ATTR_TRANSITION] = transition

        if self._attr_is_on:
            state_attrs = collect_turn_on_attributes(
                self.state_attributes,
                self.supported_color_modes,
            )
            original_state = self._hass.states.get(self._original_entity_id)
            original_attrs = (original_state.attributes or {}) if original_state else {}

            before_off_attrs = self._state_attributes_for_before_off()

            for k, v in state_attrs.items():
                if k in original_attrs:
                    if v != original_attrs[k]:
                        if original_state is None or original_state.state != STATE_ON:
                            if k in before_off_attrs and v != before_off_attrs[k]:
                                params[k] = v
                        else:
                            params[k] = v
                else:
                    params[k] = v

            self._debug_log("Applying params to original entity %s", params)

            params = {k: v for k, v in params.items() if v is not None}

            await self.async_original_turn_on(**params)
        else:
            params = {k: v for k, v in params.items() if v is not None}

            await self.async_original_turn_off(**params)
